"""One existing native admitted job → provisional Workspace, default off.

No model is enrolled by this module. The caller must supply the independently
current owner observation for the exact reviewed model/runtime/configuration.
An interrupted or withheld job remains sealed and is never replayed. Human
review and canonical publication are separate; this module accepts no facts.
"""

from knowledge_engine.canonical_dispatch import CanonicalDispatchAdmission
from knowledge_engine.durable_extraction import DurableHold
from knowledge_engine.occurrence_compatibility import NativeAdmittedWorkspace


class CanonicalNativeWorker:
    def __init__(self, admission, prove_runtime):
        if type(admission) is not CanonicalDispatchAdmission or not callable(prove_runtime):
            raise ValueError("Native worker requires enrolled admission and runtime proof")
        self._admission, self._prove_runtime = admission, prove_runtime

    def run_once(self):
        """Take exactly one durably admitted handoff; no scheduling or retry."""
        return self._run_once(pending=self._admission.result_enabled)[0]

    def _run_once_pending(self):
        """Opt-in internal capture of pending material, not RESULT authority.

        One admission only, no network export, persistence, retry or bearer
        retention. The ordinary worker keeps its original status-only API.
        An independent enrolled result verifier is still required.
        """
        return self._run_once(pending=True)

    def _run_once(self, *, pending):
        job = self._admission.take()
        try:
            from knowledge_engine.collaborative import Workspace
            from knowledge_engine import pipeline
            scope = NativeAdmittedWorkspace(job,self._prove_runtime)
            cp = scope.checkpoint
            config = scope.binding["nativeExtractionConfig"]
            directory = cp.directory.parent
            with cp:
                cp.require_stage("DISPATCH_ADMITTED")
                cp.require_stage("EVIDENCE_BOUND")
                scope.current("inspect")
                output = directory / "stock"
                output.mkdir(mode=0o700)
                workspace = Workspace(directory,None,None,native_fixture=scope)
                pages = scope.pages
                kwargs = {"model_url":config["modelOrigin"],"timeout":config["timeoutSeconds"],
                          "checkpoint":cp,"benchmark_capture":job.capture}
                candidates = pipeline.run_pass_a(pages,output,config["model"],**kwargs)
                scope.current("inspect")
                pipeline.run_pass_b(pages,candidates,output,config["model"],**kwargs)
                scope.current("commit")
                result = workspace.stage_admitted_native(job.capture)
                if result != "incomplete":
                    raise DurableHold("Native provisional result withheld")
                material = (workspace._native_final_custody(pending_material=True)
                            if pending else None)
            if self._admission.result_enabled:
                self._admission._stage_result(job,material)
            return result,material
        except Exception:
            # Preserve the exact checkpoint/private evidence and do not
            # expose an upstream credential/model response or try again.
            return "withheld",None
        finally:
            self._admission.finish(job)
