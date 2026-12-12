"""Offline context and asynchronous projection through actual copy and server services."""
import json
import os
import sqlite3
from contextlib import closing
from unittest import mock

import _suite_home  # noqa: F401
from test_db_copy_service import CopyBed, start_service, _wait
from galaxia.agents.context import building, service
from galaxia.agents.context.ops import Ops
from galaxia.agents.context.store import connection, owner
from galaxia.agents.execution.harnesses import handoff
from galaxia.core import home as homes
from galaxia.utils import rpc


class LocalContext(CopyBed):
    def make_databases(self):
        super().make_databases()
        with closing(sqlite3.connect(homes.context_db(self.server))) as conn:
            conn.execute("DROP TABLE _builds")

    def test_offline_rewrite_restart_upload_and_read_back(self):
        with building.at(self.home) as h, mock.patch.dict(os.environ, {
                "GALAXIA_LOG_SOCKET": homes.log_socket(self.home), "GALAXIA_DB_SOCKET": homes.db_socket(self.home)}):
            h.ensure()
            self.addCleanup(connection.release)
            ops = Ops(h.manager)
            self.stop_server()
            def rewrite(text):
                return ops.rewrite(group="g", properties={"channel": "c"},
                                   events=[{"type": "user_message", "payload": text, "id": text}])
            with mock.patch.object(self.running.svc.up, "call", side_effect=AssertionError("foreground upstream call")):
                first = rewrite("first")
                self.assertIn("first", [item.get("payload") for item in first["context"]], first)
                connection.release()
                second = rewrite("second")
                self.assertIn("first", [item.get("payload") for item in second["context"]], second)
                self.assertIn("second", [item.get("payload") for item in second["context"]], second)
                side = ops.context(group="g", properties={"channel":"c"}, events=[], latest_types=["user_message"])
                self.assertIn("second", [i.get("payload") for i in side["context"]], side)
                self.assertTrue(ops.measured(group="g", read_id=second["read_id"], tokens=77)["recorded"])
                self.assertEqual(ops.counted(group="g", properties={"channel":"c"}, counts={"first":123})["events"], 1)
                from galaxia.agents.context.policies.proactive_context_manager import tables
                local = connection.connection("g")
                row = local.execute("SELECT row_id FROM events WHERE event_id='first'").fetchone()[0]
                build = tables.create_build(local, "c")
                tables.settle_build(local, build, "ready", through_row=row, open_from_row=row)
                with local:
                    local.execute("INSERT INTO tasks(channel_key,task_index,name,first_row,last_row) VALUES ('c',0,'one',?,?)",
                                  (row,row))
            self.proc = start_service(self.server)
            # An unrelated event has taken the row number the owner used offline.
            from galaxia.core.log import log_client
            remote = log_client.connect(homes.log_socket(self.server))
            self.addCleanup(remote.rpc.close)
            remote.declare(db=homes.log_db(self.server), types=[{"name": "outside"}])
            remote.insert(db=homes.log_db(self.server), events=[{"type": "outside", "payload": "another client"}])
            owner.synchronize(self.home)
            src = self.there("agents/context.db")
            self.assertEqual(src.execute("SELECT real_tokens FROM _reads ORDER BY read_id").fetchall(), [(None,), (77,)])
            log = self.there("log.db")
            self.assertEqual(log.execute("SELECT count(*) FROM events WHERE event_id IN ('first','second')").fetchone()[0], 2)
            owner.synchronize(self.home)
            self.assertEqual(src.execute("SELECT count(*) FROM _reads").fetchone()[0], 2)
            self.assertEqual(log.execute("SELECT tokens FROM events WHERE event_id='first'").fetchone()[0], 123)
            remote_first = log.execute("SELECT row_id FROM events WHERE event_id='first'").fetchone()[0]
            self.assertEqual(src.execute("SELECT through_row FROM _builds WHERE channel_key='c'").fetchone()[0], remote_first)
            self.assertEqual(src.execute("SELECT first_row FROM tasks WHERE name='one'").fetchone()[0], remote_first)
            src.execute("ATTACH DATABASE ? AS log", (homes.log_db(self.server),))
            self.assertEqual(src.execute("SELECT event_id FROM _reads JOIN events USING(row_id) ORDER BY read_id").fetchall(),
                             [("first",), ("second",)])
            self.assertTrue(self.running.svc.copy_of(homes.log_db(self.home)).settle())
            owner.synchronize(self.home)
            remote.withdraw(db=homes.log_db(self.server), rows=[remote_first])
            self.assertTrue(self.running.svc.copy_of(homes.log_db(self.home)).settle())
            owner.synchronize(self.home)
            with closing(owner.connect(self.home)) as local:
                self.assertEqual(local.execute("SELECT event_id FROM events JOIN _withdrawn USING(row_id)").fetchall(), [("first",)])
                self.assertEqual(local.execute("SELECT count(*) FROM events WHERE payload_json=?", ('"another client"',)).fetchone()[0], 1)
                self.assertEqual(local.execute("SELECT count(*) FROM events WHERE event_id='first'").fetchone()[0], 1)

    def test_rewrite_reads_portable_harness_history_from_the_durable_log(self):
        with building.at(self.home) as h, mock.patch.dict(os.environ, {
                "GALAXIA_LOG_SOCKET": homes.log_socket(self.home), "GALAXIA_DB_SOCKET": homes.db_socket(self.home)}):
            h.ensure()
            self.addCleanup(connection.release)
            self.stop_server()
            props = {"channel": "c"}
            ops = Ops(h.manager)
            with mock.patch.object(self.running.svc.up, "call", side_effect=AssertionError("foreground upstream call")):
                first = ops.rewrite(group="g", properties=props, events=[
                    {"type": "user_message", "payload": "first", "id": "first", "text": "Earlier instruction."}])
                self.assertIn("first", [item.get("id") for item in first["context"]])
                old = [
                    {"type": "reply_part", "id": "part", "properties": {"answer_id": "reply"},
                     "payload": {"type": "agent_message", "text": "Earlier reply."}},
                    {"type": "reply_end", "id": "end", "properties": {"answer_id": "reply"}, "payload": {}},
                    {"type": "tool_output", "id": "result", "payload": "done", "text": "Stored tool result."},
                ]
                ops.insert(group="g", properties=props, events=old)
                homes.run(self.home, make=True)
                socket = homes.context_socket(self.home)
                class LostAck(Ops):
                    def insert(self, *args, **kwargs):
                        result = super().insert(*args, **kwargs)
                        if result["rows"][0] is not None:
                            raise rpc.Lost("the switch committed before the connection was lost")
                        return result

                server = rpc.serve(socket, service.interface(), LostAck(h.manager))
                self.addCleanup(server.stop)
                with mock.patch.object(homes, "galaxia", return_value=self.home):
                    handoff.record_boundary("g", "c", "switch", None, "claude", "codex")
                    handoff.record_boundary("g", "c", "switch", None, "claude", "codex")
                connection.release()
                second = ops.rewrite(group="g", properties=props, events=[
                    {"type": "user_message", "payload": "second", "id": "second", "text": "Next question."}])
                side = ops.context(group="g", properties=props, events=[], latest_types=["user_message"])
                for result in (second, side):
                    items = result["context"]
                    portable = [item["text"] for item in items if item.get("name") == "Earlier conversation"]
                    self.assertEqual(portable, ["User: Earlier instruction.", "Earlier tool result: Stored tool result.",
                                                "Assistant: Earlier reply."], result)
                    self.assertNotIn("first", [item.get("id") for item in items])
                    self.assertIn("second", [item.get("id") for item in items])
                local = connection.connection("g")
                sizes = local.execute("SELECT sent_tokens FROM _reads WHERE read_id=?", (second["read_id"],))
                self.assertEqual(second["sent_tokens"], sizes.fetchone()[0])
                self.assertIsNone(side["read_id"])
                ordered = "SELECT event_id FROM events WHERE event_id IN ('result', 'switch') ORDER BY row_id"
                self.assertEqual(local.execute(ordered).fetchall(), [("result",), ("switch",)])
            self.proc = start_service(self.server)
            owner.synchronize(self.home)
            owner.synchronize(self.home)
            self.assertEqual(self.there("log.db").execute(ordered).fetchall(), [("result",), ("switch",)])

    def test_scope_change_removes_the_old_groups_history(self):
        from galaxia.core.db import changes, copy
        from galaxia.core.log import log_client
        remote = log_client.connect(homes.log_socket(self.server))
        self.addCleanup(remote.rpc.close)
        path = homes.log_db(self.server)
        remote.declare(db=path, types=[{"name": "note", "properties": [{"name": "channel"}]}])
        remote.insert(db=path, events=[{"type": "note", "properties": {"channel": "private"}, "payload": "secret"}])
        self.assertTrue(self.running.svc.copy_of(homes.log_db(self.home)).settle())
        pair = owner.seed(self.home)
        with closing(owner.readonly(pair / "log.db")) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0], 1)
        with building.at(self.home) as h:
            h.ensure()
            self.addCleanup(connection.release)
            accepted = Ops(h.manager).rewrite(group="g", properties={"channel":"private"},
                                               events=[{"type":"user_message", "payload":"queued", "id":"queued"}])
            self.assertTrue(accepted["context"], accepted)
        with open(os.path.join(self.server, changes.COPIES_FILE), "w") as f:
            json.dump({"copies": {"vm1": {"scope": {"groups": []}}}}, f)
        for which in (homes.log_db, homes.context_db):
            replica = self.running.svc.copy_of(which(self.home))
            replica.want()
            self.assertTrue(_wait(lambda: (copy.applied_position(which(self.home)) or {}).get("scope", "whole") != "whole"))
        owner.seed(self.home)
        with closing(owner.readonly(pair / "log.db")) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0], 0)
        with building.at(self.home):
            owner.synchronize(self.home)
        upstream = self.there("agents/context.db")
        self.assertEqual(upstream.execute("SELECT count(*) FROM _reads").fetchone()[0], 1)
        self.assertEqual(self.there("log.db").execute("SELECT count(*) FROM events WHERE event_id='queued'").fetchone()[0], 1)

    def test_worker_restarts_offline_and_drains_without_another_request(self):
        from context_lines import Service
        from galaxia.agents.context import service
        from galaxia.agents.protocols import context_client
        from galaxia.utils import rpc

        def start():
            process = Service(self.home)
            self.addCleanup(process.stop)
            homes.run(self.home, make=True)
            sock = homes.context_socket(self.home)
            process._start([service.RUN, "--home", self.home, "--socket", sock, "--worker", "1"], "context.log")
            self.assertTrue(_wait(lambda: rpc.ping(sock, 0.5) is not None))
            client = context_client.connect(sock)
            self.addCleanup(client.rpc.close)
            return process, client

        self.stop_server()
        proc, ctx = start()
        result = ctx.rewrite(group="g", events=[{"type":"user_message","payload":"offline","id":"one"}],
                             properties={"channel":"owner"})
        self.assertIn("offline", [item.get("payload") for item in result["context"]], result)
        proc.stop()
        _, ctx = start()
        self.assertTrue(ctx.measured(group="g", read_id=result["read_id"], tokens=42)["recorded"])
        self.proc = start_service(self.server)
        upstream = self.there("agents/context.db")
        self.assertTrue(_wait(lambda: upstream.execute("SELECT real_tokens FROM _reads").fetchall() == [(42,)], seconds=20))
