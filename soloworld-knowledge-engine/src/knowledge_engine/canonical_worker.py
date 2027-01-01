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
                return result
        except Exception:
            # Preserve the exact checkpoint/private evidence and do not
            # expose an upstream credential/model response or try again.
            return "withheld"
        finally:
            self._admission.finish(job)
