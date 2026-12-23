#include <jni.h>
#include <llama.h>

#include <algorithm>
#include <chrono>
#include <cstddef>
#include <atomic>
#include <cstdint>
#include <mutex>
#include <string>
#include <vector>

namespace {
std::mutex g_mutex;
std::atomic<bool> g_cancelled{false};
// Derived from grammars/json.gbnf at the pinned llama.cpp source commit.
constexpr const char * JSON_OBJECT_GRAMMAR = R"GBNF(
root   ::= object
value  ::= object | array | string | number | ("true" | "false" | "null") ws
object ::=
  "{" ws (
            string ":" ws value
    ("," ws string ":" ws value)*
  )? "}" ws
array  ::=
  "[" ws (
            value
    ("," ws value)*
  )? "]" ws
string ::=
  "\"" (
    [^"\\\\\\x7F\\x00-\\x1F] |
    "\\\\" (["\\\\bfnrt] | "u" [0-9a-fA-F]{4})
  )* "\\"" ws
number ::= ("-"? ([0-9] | [1-9] [0-9]{0,15})) ("." [0-9]+)? ([eE] [-+]? [0-9] [1-9]{0,15})? ws
ws ::= [ \\t\\n]{0,20}
)GBNF";
bool g_backend_initialized = false;
llama_model * g_model = nullptr;
llama_context * g_context = nullptr;

void append_utf8(std::string & output, uint32_t codepoint) {
    if (codepoint <= 0x7f) {
        output.push_back(static_cast<char>(codepoint));
    } else if (codepoint <= 0x7ff) {
        output.push_back(static_cast<char>(0xc0 | (codepoint >> 6)));
        output.push_back(static_cast<char>(0x80 | (codepoint & 0x3f)));
    } else if (codepoint <= 0xffff) {
        output.push_back(static_cast<char>(0xe0 | (codepoint >> 12)));
        output.push_back(static_cast<char>(0x80 | ((codepoint >> 6) & 0x3f)));
        output.push_back(static_cast<char>(0x80 | (codepoint & 0x3f)));
    } else {
        output.push_back(static_cast<char>(0xf0 | (codepoint >> 18)));
        output.push_back(static_cast<char>(0x80 | ((codepoint >> 12) & 0x3f)));
        output.push_back(static_cast<char>(0x80 | ((codepoint >> 6) & 0x3f)));
        output.push_back(static_cast<char>(0x80 | (codepoint & 0x3f)));
    }
}

void release_locked() {
    if (g_context != nullptr) {
        llama_free(g_context);
        g_context = nullptr;
    }
    if (g_model != nullptr) {
        llama_model_free(g_model);
        g_model = nullptr;
    }
}

void throw_state(JNIEnv * env, const char * message) {
    jclass exception = env->FindClass("java/lang/IllegalStateException");
    if (exception != nullptr) env->ThrowNew(exception, message);
}

std::string jstring_to_utf8(JNIEnv * env, jstring value) {
    if (value == nullptr) return {};
    const jsize length = env->GetStringUTFLength(value);
    const char * chars = env->GetStringUTFChars(value, nullptr);
    if (chars == nullptr) return {};
    std::string result(chars, static_cast<size_t>(length));
    env->ReleaseStringUTFChars(value, chars);
    return result;
}

std::u16string utf8_to_utf16(const std::string & input) {
    std::u16string output;
    size_t index = 0;
    while (index < input.size()) {
        const uint8_t first = static_cast<uint8_t>(input[index++]);
        uint32_t codepoint = 0;
        size_t continuation = 0;
        if ((first & 0x80) == 0) {
            codepoint = first;
        } else if ((first & 0xe0) == 0xc0) {
            codepoint = first & 0x1f;
            continuation = 1;
        } else if ((first & 0xf0) == 0xe0) {
            codepoint = first & 0x0f;
            continuation = 2;
        } else if ((first & 0xf8) == 0xf0) {
            codepoint = first & 0x07;
            continuation = 3;
        } else {
            codepoint = 0xfffd;
        }
        for (size_t i = 0; i < continuation && index < input.size(); ++i) {
            const uint8_t next = static_cast<uint8_t>(input[index++]);
            if ((next & 0xc0) != 0x80) {
                codepoint = 0xfffd;
                break;
            }
            codepoint = (codepoint << 6) | (next & 0x3f);
        }
        if (codepoint <= 0xffff) {
            output.push_back(static_cast<char16_t>(codepoint));
        } else if (codepoint <= 0x10ffff) {
            codepoint -= 0x10000;
            output.push_back(static_cast<char16_t>(0xd800 + (codepoint >> 10)));
            output.push_back(static_cast<char16_t>(0xdc00 + (codepoint & 0x3ff)));
        } else {
            output.push_back(static_cast<char16_t>(0xfffd));
        }
    }
    return output;
}

bool set_batch_token(llama_batch & batch, int32_t index, llama_token token, llama_pos position, bool logits) {
    if (batch.token == nullptr || batch.pos == nullptr || batch.n_seq_id == nullptr ||
        batch.seq_id == nullptr || batch.logits == nullptr) return false;
    batch.token[index] = token;
    batch.pos[index] = position;
    batch.n_seq_id[index] = 1;
    batch.seq_id[index][0] = 0;
    batch.logits[index] = logits ? 1 : 0;
    return true;
}
}  // namespace

extern "C" JNIEXPORT jboolean JNICALL
Java_id_dw_terminal_LlamaCppNative_nativeLoadModel(
    JNIEnv * env, jobject, jstring model_path, jint context_tokens, jint thread_count) {
    if (model_path == nullptr || context_tokens < 128 || context_tokens > 2048 ||
        thread_count < 1 || thread_count > 8) {
        throw_state(env, "Konfigurasi model lokal tidak valid.");
        return JNI_FALSE;
    }
    const std::string path = jstring_to_utf8(env, model_path);
    if (path.empty()) {
        throw_state(env, "Path model lokal tidak valid.");
        return JNI_FALSE;
    }
    std::lock_guard<std::mutex> lock(g_mutex);
    release_locked();
    g_cancelled.store(false);
    if (!g_backend_initialized) {
        llama_backend_init();
        g_backend_initialized = true;
    }
    llama_model_params model_params = llama_model_default_params();
    model_params.n_gpu_layers = 0;
    g_model = llama_model_load_from_file(path.c_str(), model_params);
    if (g_model == nullptr) {
        throw_state(env, "File GGUF tidak kompatibel atau model gagal dimuat.");
        return JNI_FALSE;
    }
    llama_context_params context_params = llama_context_default_params();
    context_params.n_ctx = static_cast<uint32_t>(context_tokens);
    context_params.n_batch = 128;
    context_params.n_threads = thread_count;
    context_params.n_threads_batch = thread_count;
    context_params.offload_kqv = false;
    g_context = llama_init_from_model(g_model, context_params);
    if (g_context == nullptr) {
        release_locked();
        throw_state(env, "Konteks inferensi tidak dapat dibuat.");
        return JNI_FALSE;
    }
    return JNI_TRUE;
}

extern "C" JNIEXPORT jstring JNICALL
Java_id_dw_terminal_LlamaCppNative_nativeGenerate(
    JNIEnv * env, jobject, jstring prompt_text, jint max_tokens, jboolean json_mode) {
    if (prompt_text == nullptr || max_tokens < 1 || max_tokens > 128) {
        throw_state(env, "Prompt atau batas token tidak valid.");
        return nullptr;
    }
    const std::string prompt = jstring_to_utf8(env, prompt_text);
    if (prompt.empty()) {
        throw_state(env, "Prompt tidak dapat dikonversi ke UTF-8.");
        return nullptr;
    }
    if (prompt.empty() || prompt.size() > 12000) {
        throw_state(env, "Prompt harus berisi 1–12000 byte UTF-8.");
        return nullptr;
    }

    std::lock_guard<std::mutex> lock(g_mutex);
    if (g_model == nullptr || g_context == nullptr) {
        throw_state(env, "Model lokal belum dimuat.");
        return nullptr;
    }
    llama_memory_clear(llama_get_memory(g_context), true);
    const llama_vocab * vocab = llama_model_get_vocab(g_model);
    int32_t token_count = llama_tokenize(
        vocab, prompt.c_str(), static_cast<int32_t>(prompt.size()), nullptr, 0, true, false);
    if (token_count >= 0) {
        throw_state(env, "Tokenisasi prompt gagal.");
        return nullptr;
    }
    std::vector<llama_token> tokens(static_cast<size_t>(-token_count));
    token_count = llama_tokenize(
        vocab, prompt.c_str(), static_cast<int32_t>(prompt.size()),
        tokens.data(), static_cast<int32_t>(tokens.size()), true, false);
    if (token_count <= 0 || static_cast<uint32_t>(token_count + max_tokens) > llama_n_ctx(g_context)) {
        throw_state(env, "Prompt terlalu panjang untuk context runtime yang tersedia.");
        return nullptr;
    }
    tokens.resize(static_cast<size_t>(token_count));

    llama_batch prompt_batch = llama_batch_init(token_count, 0, 1);
    if (prompt_batch.token == nullptr || prompt_batch.pos == nullptr ||
        prompt_batch.n_seq_id == nullptr || prompt_batch.seq_id == nullptr ||
        prompt_batch.logits == nullptr) {
        llama_batch_free(prompt_batch);
        throw_state(env, "Alokasi batch prompt gagal.");
        return nullptr;
    }
    prompt_batch.n_tokens = token_count;
    for (int32_t i = 0; i < token_count; ++i) {
        if (!set_batch_token(prompt_batch, i, tokens[static_cast<size_t>(i)], i, i == token_count - 1)) {
            llama_batch_free(prompt_batch);
            throw_state(env, "Batch prompt tidak valid.");
            return nullptr;
        }
    }
    const int decode_result = llama_decode(g_context, prompt_batch);
    llama_batch_free(prompt_batch);
    if (decode_result != 0) {
        throw_state(env, "Evaluasi prompt gagal pada runtime lokal.");
        return nullptr;
    }

    auto sampler_params = llama_sampler_chain_default_params();
    llama_sampler * sampler = llama_sampler_chain_init(sampler_params);
    if (sampler == nullptr) {
        throw_state(env, "Sampler runtime tidak dapat dibuat.");
        return nullptr;
    }
    if (json_mode == JNI_TRUE) {
        llama_sampler * grammar = llama_sampler_init_grammar(vocab, JSON_OBJECT_GRAMMAR, "root");
        if (grammar == nullptr) {
            llama_sampler_free(sampler);
            throw_state(env, "Grammar JSON tidak dapat dibuat.");
            return nullptr;
        }
        llama_sampler_chain_add(sampler, grammar);
    }
    llama_sampler_chain_add(sampler, llama_sampler_init_temp(0.7f));
    llama_sampler_chain_add(sampler, llama_sampler_init_dist(LLAMA_DEFAULT_SEED));

    std::string output;
    output.reserve(static_cast<size_t>(max_tokens) * 8);
    llama_pos position = token_count;
    constexpr auto generation_timeout = std::chrono::seconds(120);
    const auto generation_deadline = std::chrono::steady_clock::now() + generation_timeout;
    bool output_limit_reached = false;
    for (int32_t i = 0; i < max_tokens && !g_cancelled.load() &&
         std::chrono::steady_clock::now() < generation_deadline; ++i) {
        const llama_token next = llama_sampler_sample(sampler, g_context, -1);
        if (llama_vocab_is_eog(vocab, next)) break;

        char piece[512];
        int32_t piece_size = llama_token_to_piece(vocab, next, piece, sizeof(piece), 0, false);
        if (piece_size < 0) {
            llama_sampler_free(sampler);
            throw_state(env, "Token hasil tidak dapat dikonversi ke teks.");
            return nullptr;
        }
        constexpr size_t max_output_bytes = 8192;
        if (output.size() + static_cast<size_t>(piece_size) > max_output_bytes) {
            output_limit_reached = true;
            break;
        }
        output.append(piece, static_cast<size_t>(piece_size));

        llama_batch next_batch = llama_batch_init(1, 0, 1);
        if (next_batch.token == nullptr || !set_batch_token(next_batch, 0, next, position, true)) {
            llama_batch_free(next_batch);
            llama_sampler_free(sampler);
            throw_state(env, "Alokasi batch token gagal.");
            return nullptr;
        }
        next_batch.n_tokens = 1;
        const int step_result = llama_decode(g_context, next_batch);
        llama_batch_free(next_batch);
        if (step_result != 0) {
            llama_sampler_free(sampler);
            throw_state(env, "Generasi token gagal pada runtime lokal.");
            return nullptr;
        }
        ++position;
    }
    llama_sampler_free(sampler);
    if (g_cancelled.load()) {
        throw_state(env, "Inferensi lokal dibatalkan.");
        return nullptr;
    }
    if (output_limit_reached) {
        throw_state(env, "Balasan model lokal melewati batas ukuran 8192 byte.");
        return nullptr;
    }
    if (std::chrono::steady_clock::now() >= generation_deadline) {
        throw_state(env, "Inferensi lokal melewati batas waktu 120 detik.");
        return nullptr;
    }
    const std::u16string utf16 = utf8_to_utf16(output);
    return env->NewString(
        reinterpret_cast<const jchar *>(utf16.data()),
        static_cast<jsize>(utf16.size())
    );
}

extern "C" JNIEXPORT void JNICALL
Java_id_dw_terminal_LlamaCppNative_nativeResetCancellation(JNIEnv *, jobject) {
    g_cancelled.store(false);
}

extern "C" JNIEXPORT void JNICALL
Java_id_dw_terminal_LlamaCppNative_nativeCancel(JNIEnv *, jobject) {
    g_cancelled.store(true);
}

extern "C" JNIEXPORT void JNICALL
Java_id_dw_terminal_LlamaCppNative_nativeRelease(JNIEnv *, jobject) {
    g_cancelled.store(true);
    std::lock_guard<std::mutex> lock(g_mutex);
    release_locked();
}
