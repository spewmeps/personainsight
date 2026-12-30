"""Opt-in live tests against a disposable database with the Huawei driver."""

import os
from unittest import TestCase, skipUnless
from uuid import uuid4

from personainsight.repositories.database import transaction
from personainsight.repositories.db_driver import execute_values, json_param


@skipUnless(
    os.getenv("TEST_PROFILE_DB") == "1" and os.getenv("MEM0_DB_DRIVER") == "gaussdb",
    "requires GaussDB driver and test database",
)
class GaussDBTests(TestCase):
    def test_parameters_and_reuse(self):
        token = uuid4()
        with self.assertRaisesRegex(ValueError, "rollback"), transaction() as cur:
            cur.execute(
                "CREATE TEMPORARY TABLE test_driver_batch(id int, payload jsonb, token uuid)"
            )
            execute_values(
                cur,
                "INSERT INTO test_driver_batch VALUES %s",
                [(i, json_param({"x": "a'b%"}), token) for i in range(3)],
                template="(%s,%s::jsonb,%s)",
                page_size=2,
            )
            with transaction() as nested:
                self.assertIs(cur.connection, nested.connection)
                nested.execute(
                    "SELECT id,payload,token FROM test_driver_batch WHERE (id, payload->>'x') IN %s ORDER BY id",
                    (((0, "a'b%"), (2, "a'b%")),),
                )
                self.assertEqual(
                    nested.fetchall(), [(i, {"x": "a'b%"}, token) for i in (0, 2)]
                )
            raise ValueError("rollback")
        with transaction() as cur:
            cur.execute("SELECT 1")
            self.assertEqual(cur.fetchone(), (1,))

    def test_admin_engine(self):
        from personainsight.repositories.orm import engine
        from sqlalchemy import text

        for _ in range(2):
            with engine.begin() as connection:
                self.assertTrue(
                    connection.exec_driver_sql("SELECT version()").scalar_one()
                )
                self.assertEqual(
                    connection.execute(
                        text("SELECT :value"), {"value": "a'b"}
                    ).scalar_one(),
                    "a'b",
                )
