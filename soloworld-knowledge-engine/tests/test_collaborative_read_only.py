"""The local read-only entry must never create a workspace or start discovery."""
from contextlib import contextmanager
from http.client import HTTPConnection
import json
import os
import threading
from unittest import TestCase
from unittest.mock import patch

from knowledge_engine import collaborative_http as http

ENV={
    "KE_COLLABORATIVE_PORT":"19487","KE_OIDC_INTROSPECTION_URL":"https://localhost/realm/introspect",
    "KE_OIDC_ISSUER":"https://localhost/realm","KE_OIDC_AUDIENCE":"ke","KE_OIDC_HUMAN_CLIENT_ID":"web",
    "KE_OIDC_CLIENT_ID":"test-introspection","KE_OIDC_CLIENT_SECRET":"synthetic",
    "KE_POLL_SECONDS":"30","KE_GUARDED_RECEIPT_LIFECYCLE":"1",
}

class ReadOnlyStartupTests(TestCase):
    def test_real_listener_only_exposes_exact_readiness(self):
        def unexpected(*args,**kwargs):
            raise AssertionError("readiness must not introspect a request")
        with http.create_server(("127.0.0.1",0),None,unexpected,read_only=True) as server:
            runner=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.01})
            runner.start()
            try:
                connection=HTTPConnection("127.0.0.1",server.server_port,timeout=2)
                try:
                    for verb,path,status in [
                        ("GET","/health",200),("POST","/health",404),("GET","/health?q=1",404),
                        ("GET","/v1/workspace",404),("POST","/v1/discovery",404),
                        ("POST",http._LIFECYCLE,404),
                    ]:
                        connection.request(verb,path,headers={"Authorization":"Bearer synthetic"})
                        response=connection.getresponse()
                        self.assertEqual(response.status,status)
                        self.assertEqual(response.getheader("Cache-Control"),"no-store")
                        body=json.loads(response.read())
                        if status==200: self.assertEqual(body,{"status":"ok","mode":"read-only"})
                finally:
                    connection.close()
            finally:
                server.shutdown()
                runner.join(2)
                self.assertFalse(runner.is_alive())
            self.assertIsNone(server._poll)

    def test_actual_main_ignores_write_and_provider_configuration(self):
        calls=[]
        @contextmanager
        def fake_server(address,workspace,verifier,**opts):
            self.assertEqual(address,("127.0.0.1",19487))
            self.assertIsNone(workspace)
            self.assertIsInstance(verifier,http.IntrospectionVerifier)
            self.assertEqual(opts,{"read_only":True})
            class Server:
                def serve_forever(self):
                    calls.append("serve")
            yield Server()
        def unexpected(*args,**kwargs):
            raise AssertionError("provider or workspace constructed")
        with patch.dict(os.environ,ENV,clear=True),patch.multiple(http,create_server=fake_server,
                Workspace=unexpected,EvidenceClient=unexpected,engine_discovery=unexpected):
            self.assertEqual(http.main_read_only(),0)
        self.assertEqual(calls,["serve"])

    def test_rejects_insecure_or_malformed_startup_before_bind(self):
        for settings in ({"KE_COLLABORATIVE_PORT":"019487"},{"KE_COLLABORATIVE_PORT":"70000"},
                         {"KE_OIDC_INTROSPECTION_URL":"http://localhost/introspect"},
                         {"KE_OIDC_HUMAN_CLIENT_ID":""}):
            with self.subTest(settings=settings),patch.dict(os.environ,ENV|settings,clear=True),patch.object(
                    http,"create_server",side_effect=AssertionError("must not bind")):
                with self.assertRaises(SystemExit):
                    http.main_read_only()

    def test_read_only_rejects_mixed_server_configuration(self):
        with self.assertRaises(ValueError):
            http.create_server(("127.0.0.1",0),None,None,poll_interval=30,read_only=True)
        with self.assertRaises(ValueError):
            http.create_server(("127.0.0.1",0),object(),None,read_only=True)
