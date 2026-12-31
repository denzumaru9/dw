# Third-party notices

## SWE-agent / mini-swe-agent — context compaction strategy

DW's local conversation history compaction is adapted from the context-preservation and compaction approach in:

- Project: https://github.com/SWE-agent/mini-swe-agent
- Source files consulted: `src/minisweagent/context/compact.py` and `src/minisweagent/context/_utils.py`
- Copyright: Copyright (c) 2025 Kilian A. Lieret and Carlos E. Jimenez
- License: MIT

DW rewrites the strategy to use its own bounded mailbox history, local inference adapter, and conversation prompt. DW does not import mini-swe-agent, its model/environment abstractions, shell executor, dependencies, or runtime services.

### MIT License

Copyright (c) 2025 Kilian A. Lieret and Carlos E. Jimenez

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
