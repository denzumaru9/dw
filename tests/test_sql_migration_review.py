import unittest
from dw_engine.sql_migration_review import review_postgres_migration
class PostgresMigrationReviewTests(unittest.TestCase):
    def test_flags_destructive_ddl(self):
        result=review_postgres_migration("DROP TABLE customers;")
        self.assertEqual(result["findings"][0]["rule"],"DESTRUCTIVE_DDL")
    def test_flags_unbounded_delete_but_not_bounded_delete(self):
        result=review_postgres_migration("DELETE FROM events; DELETE FROM users WHERE id = 7;")
        rules=[item["rule"] for item in result["findings"]]
        self.assertIn("UNBOUNDED_WRITE",rules)
        self.assertEqual(rules.count("UNBOUNDED_WRITE"),1)
    def test_flags_index_lock_and_required_column_risks(self):
        result=review_postgres_migration("CREATE INDEX idx_x ON x(a); ALTER TABLE x ADD COLUMN y text NOT NULL;")
        rules={item["rule"] for item in result["findings"]}
        self.assertIn("NONCONCURRENT_INDEX",rules)
        self.assertIn("NOT_NULL_WITHOUT_DEFAULT",rules)
    def test_ignores_comment_examples(self):
        result=review_postgres_migration("-- DROP TABLE old;\nSELECT 1;")
        self.assertEqual(result["finding_count"],0)
    def test_invalid_input_rejected(self):
        with self.assertRaises(TypeError): review_postgres_migration(None)
if __name__ == "__main__": unittest.main()
