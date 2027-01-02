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

    def _run_literal(self, job, *, pending):
        from knowledge_engine.native_extraction_configuration import checkpoint_literal_config
        from knowledge_engine.occurrence_compatibility import (native_legal_literals,
            pending_provider_free_literals, encode)
        from knowledge_engine.durable_extraction import DurableExtraction
        from knowledge_engine.evidence_wire import canonical_sha256
        from knowledge_engine.canonical_case_read import canonical_subject_sha256
        binding = job.session.checkpoint_binding()
        config = checkpoint_literal_config(binding)
        if config is None or encode(job.checkpoint.binding_data) != encode(binding):
            raise DurableHold("Literal admitted binding withheld")
        pages = job.pages
        def current(phase):
            job.session.reconcile_checkpoint(phase)
            observed = self._prove_runtime()
            if type(observed) is not dict or encode(observed) != encode(config):
                raise DurableHold("Literal runtime proof withheld")
        cp = DurableExtraction(job.checkpoint.directory,binding,current)
        with cp:
            cp.require_stage("DISPATCH_ADMITTED")
            cp.require_stage("EVIDENCE_BOUND")
            current("inspect")
            frame = native_legal_literals(binding,pages,[])
            proposals = pending_provider_free_literals(binding,pages,frame)
            current("commit")
            cp.stage("LITERAL_FINAL_PREPARED",{"schema":"KE_LITERAL_FINAL_V1","frame":frame,
                                                  "proposalsSha256":canonical_sha256(proposals)})
            records, payloads = cp.literal_final_records()
            expected = {"BINDING":{"binding":cp.binding,"schema":1},
                "EVIDENCE_BOUND":{"pages":[{k:p[k] for k in ("page_number","revision_id","text_sha256")} for p in pages]},
                "DISPATCH_ADMITTED":{"jobId":binding["job_binding"]["jobId"],"attemptId":binding["attemptId"],
                                     "leaseExpiresAt":binding["leaseExpiresAt"],"pageCount":len(pages)},
                "LITERAL_FINAL_PREPARED":{"schema":"KE_LITERAL_FINAL_V1",
                    "frame":native_legal_literals(binding,pages,[]),"proposalsSha256":canonical_sha256(proposals)}}
            if encode(payloads) != encode(expected):
                raise DurableHold("Literal final custody withheld")
            proposals = pending_provider_free_literals(binding,pages,payloads["LITERAL_FINAL_PREPARED"]["frame"])
            current("release")
            if not pending:
                return "incomplete",None
            machine = job.session._machine
            pins = dict(records)
            material = encode({"schema":"KE_NATIVE_PENDING_RESULT_MATERIAL_V1",
                "binding":binding["job_binding"],"attemptId":binding["attemptId"],
                "leaseExpiresAt":binding["leaseExpiresAt"],"workload":{"issuer":machine.issuer,
                    "subjectSha256":canonical_subject_sha256(machine.issuer,machine.subject),
                    "client":machine.client,"audience":machine.audience},
                "custodySha256":canonical_sha256(["KE_LITERAL_FINAL_CUSTODY_V1",binding,records,payloads]),
                "admissionSha256":pins["DISPATCH_ADMITTED"],"checkpointSha256":pins["LITERAL_FINAL_PREPARED"],
                "proposals":proposals})
            if len(material)>1048576+16384:
                raise DurableHold("Literal final custody withheld")
            current("release")
        if self._admission.result_enabled:
            self._admission._stage_result(job,material)
        return "incomplete",material

    def _run_once(self, *, pending):
        job = self._admission.take()
        try:
            from knowledge_engine.native_extraction_configuration import LITERAL_CHECKPOINT_SCHEMA
            if job.session.checkpoint_binding()["schema"] == LITERAL_CHECKPOINT_SCHEMA:
                return self._run_literal(job,pending=pending)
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
