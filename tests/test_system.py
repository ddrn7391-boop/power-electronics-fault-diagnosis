import asyncio, json, os, tempfile, sys, unittest, subprocess, zipfile
from unittest.mock import patch
from pathlib import Path
from fastapi.testclient import TestClient
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
from power_fault_diagnosis import api as a,blind,server
from power_fault_diagnosis.adapters.rigol import capture
from power_fault_diagnosis.buck import Buck,simulate,ALL
from power_fault_diagnosis.analysis.features import features
from power_fault_diagnosis.storage import root,read,folder

class System(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ,PEFD_HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)

    def test_scan(self):
        for k in ["esr_high","cap_loss","frequency","L_low","duty"]:
            rid=a.inject_fault({k:.72})["record_id"]
            self.assertEqual(a.diagnose_fault(rid)["candidates"][0],k)
            self.assertIn("against",a.explain_diagnosis(rid)["candidates"][0])
            self.assertTrue(zipfile.is_zipfile(a.generate_diagnosis_report(rid)["path"]))
        self.assertEqual(a.inject_fault({}),a.inject_fault({}))
        self.assertEqual(a.diagnose_fault(a.inject_fault({})["record_id"])["status"],"normal")

    def test_injection(self):
        for k in ALL:
            w=simulate(Buck(),{k:.8})
            self.assertTrue(features(w,100000))
        with self.assertRaises(ValueError):
            a.inject_fault({"bogus":1})
        w["time_s"][2]=0
        with self.assertRaises(ValueError):
            features(w,100000)

    def test_blind(self):
        b=Buck()
        truth,w=blind.generate(b,5,2,"test")
        self.assertNotEqual(truth,blind.generate(b,5,2,"train")[0])
        with patch.object(blind,"diagnose") as spy:
            blind.anonymous(dict(w,answer=truth,filename="truth"),b)
            self.assertEqual(set(spy.call_args.args[0]),{"time_s","il","sw","vout"})
            self.assertEqual(spy.call_args.args[1],b)
        result=a.run_blind_benchmark(5)
        self.assertEqual(result["result"]["n"],5)
        self.assertEqual(result,a.job_control(result["job_id"],"resume"))
        self.assertEqual(len(a.generate_fault_dataset(2)["result"]["ids"]),2)

    def test_import(self):
        f=root()/"inbox"/"data.zip"
        w=simulate(Buck(),{})
        csv="index,time_s,voltage_v,raw_code\n"+"".join(
            f"{j},{t},{y},128\n" for j,(t,y) in enumerate(zip(w["time_s"],w["vout"])))
        with zipfile.ZipFile(f,"w") as z:
            z.writestr("capture/waveform_CH1.csv",csv)
            z.writestr("analysis.json",'{"mode":" norm ","actual_sample_rate_hz":500000}')
            z.writestr("metadata.json",'{"probe":10}')
        b=Buck().model_dump()
        rid=a.import_waveform(f.name,"rigol",{"CH1":"vout"},b,"RAW",dc_confirmed=True)["record_id"]
        q=a.diagnose_fault(rid)["quality"]
        self.assertIn("undersample",q)
        self.assertIn("display_or_unknown",q)
        from power_fault_diagnosis import nonideal
        result = nonideal.diagnose_stage_capture(
            "boost", nonideal.preset("boost"), f.name, "rigol",
            {"CH1":"vout"}, raw_dc_confirmed=True)
        self.assertEqual(result["status"], "unknown")
        self.assertIn("verify RAW/DC and clipping", result["quality"])
        with self.assertRaises(ValueError):
            a.import_waveform("../data.zip","rigol",{"CH1":"vout"},b)
        for source in ["matlab","multisim"]:
            (f.parent/"s.csv").write_text(csv)
            self.assertIn("record_id",a.import_waveform("s.csv",source,{"voltage_v":"vout"},b))
        (f.parent/"waveform_data.json").write_text(json.dumps({"channels":{"CH1":{
            "time_s":w["time_s"].tolist(),"voltage_v":w["vout"].tolist()}}}))
        self.assertTrue(a.import_waveform("waveform_data.json","rigol",{"CH1":"vout"},b))

    def test_scope(self):
        with self.assertRaises(PermissionError):
            capture(root())
        with patch("http.client.HTTPConnection") as client:
            response=client.return_value.getresponse.return_value
            response.status=200
            response.read.return_value=b"PKfixture"
            self.assertEqual(capture(root(),confirmed=True),b"PKfixture")
            client.return_value.request.assert_called_once_with(
                "POST", "/api/package", None, {"Content-Type":"application/json"})
            response.status=409
            with self.assertRaisesRegex(RuntimeError, "no current frame"):
                capture(root(),confirmed=True)
            response.status=200
            capture(root(),confirmed=True,method="GET")
            self.assertEqual(client.return_value.request.call_args.args[0],"GET")
        with patch("socket.socket") as sock, patch("subprocess.check_output",side_effect=[b'{"timestamp":"a"}',b'{"zip":"a.zip"}',b'{"timestamp":"b"}']):
            sock.return_value.__enter__.return_value.connect_ex.return_value=1
            (root()/"a.zip").write_bytes(b"fixture")
            self.assertEqual(capture(root(),confirmed=True,transport="cli"),b"fixture")

    def test_capture_failure_checks_status(self):
        with patch("socket.socket") as sock:
            sock.return_value.__enter__.return_value.connect_ex.return_value=1
            for after, error in [(b'{}', subprocess.TimeoutExpired),
                                 (b'{"changed":true}', RuntimeError),
                                 (b'invalid', RuntimeError)]:
                with patch("subprocess.check_output", side_effect=[
                    b'{}', subprocess.TimeoutExpired("capture",90), after]) as cli:
                    with self.assertRaises(error):
                        capture(root(), confirmed=True, transport="cli")
                    self.assertEqual([c.args[0][3] for c in cli.call_args_list],
                                     ["status","capture","status"])
                    self.assertFalse((root()/".pefd-lock").exists())

    def test_learning(self):
        case=a.create_training_case()
        self.assertNotIn("truth",case)
        self.assertTrue(Path(case["schematic"]).exists())
        self.assertTrue(a.observe_case(case["case_id"],"il"))
        self.assertNotIn("truth",a.check_training_answer(case["case_id"],[]))

    def test_http(self):
        with TestClient(server.app("fixture")) as c:
            self.assertEqual(c.get("/tools").status_code,403)
            c.headers.update({"Authorization":"Bearer fixture"})
            self.assertEqual(set(c.get("/tools").json()),set(a.TOOLS))
            self.assertIn("record_id",c.post("/tools/inject_fault",json={"faults":{}}).json())
            self.assertEqual(c.post("/tools/inject_fault",json={"faults":{"x":2}}).status_code,400)

    def test_cli(self):
        data=subprocess.check_output([sys.executable,"-m",server.__name__,"list_fault_types"])
        self.assertEqual(json.loads(data),a.list_fault_types())

    def test_mcp(self):
        async def run():
            params=StdioServerParameters(command=sys.executable,args=["-m",server.__name__,"mcp"],
                                         env=dict(os.environ))
            async with stdio_client(params) as (r,w),ClientSession(r,w) as session:
                await session.initialize()
                self.assertEqual(len((await session.list_tools()).tools),len(a.TOOLS))
                z=await session.call_tool("inject_fault",{"faults":{"cap_loss":.6}})
                self.assertFalse(z.isError,z.content)
                self.assertIn("record_id",z.structuredContent)
        asyncio.run(run())

    def test_atomic_status(self):
        from power_fault_diagnosis.storage import write, _file_access

        path = root() / "jobs" / "state.json"
        write(path, {"done":1})
        with patch.object(Path, "replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                write(path, {"done":2})
        self.assertEqual(read(path), {"done":1})
        self.assertEqual(list(path.parent.iterdir()), [path])
        with patch("os.name", "nt"), patch("time.sleep") as pause:
            with patch.object(Path, "read_text", side_effect=[PermissionError(), "ok"]):
                self.assertEqual(_file_access(path.read_text), "ok")
                pause.assert_called_once()

    def test_resume(self):
        import time
        job=a.generate_fault_dataset(12,background=True)
        jid=job["job_id"]
        a.job_control(jid,"cancel")
        for _ in range(300):
            if a.job_control(jid)["status"]=="cancelled":
                break
            time.sleep(.01)
        self.assertEqual(a.job_control(jid)["status"],"cancelled")
        for _ in range(500):
            state=a.job_control(jid)
            if state["status"]=="completed":
                break
            if state["status"]=="cancelled":
                a.job_control(jid,"resume")
            time.sleep(.02)
        self.assertEqual(state["done"],12)

    def test_time_and_quality(self):
        for k in ("clip","undersample"):
            rid=a.inject_fault({k:1})["record_id"]
            self.assertEqual(a.diagnose_fault(rid)["status"],"unknown")
        self.assertIn("settling_s",a.extract_waveform_features(a.inject_fault({})["record_id"],0))
        with self.assertRaises(ValueError):
            a.explain_diagnosis("../outside")

    def test_compare(self):
        base=a.inject_fault({})["record_id"]
        case=a.inject_fault({"esr_high":.6})["record_id"]
        self.assertGreater(a.compare_records(case,base)["difference"]["ripple_v"],.02)
        other=a.inject_fault({},normal={"vin":20})["record_id"]
        self.assertFalse(a.compare_records(other,base)["difference"])
        _,data=asyncio.run(server.mcp.call_tool("generate_fault_dataset",{"count":1}))
        self.assertEqual(data["done"],1)
