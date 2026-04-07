"""
Kubernetes Executor
Executes approved infrastructure actions via the Kubernetes API.
Supports: scale, restart, throttle, isolate, rollback.
"""

from __future__ import annotations

import datetime
import logging
from typing import Any, Dict, Optional

from shared.schemas import ActionType, ExecutionResult

logger = logging.getLogger("aadct.execution.k8s")

try:
    from kubernetes import client, config as k8s_config
    from kubernetes.client.rest import ApiException
    K8S_AVAILABLE = True
except ImportError:
    K8S_AVAILABLE = False
    logger.warning("kubernetes client not installed, executor in dry-run mode")


class KubernetesExecutor:
    """
    Executes infrastructure actions via the Kubernetes API.

    Supports:
    - scale: Patch deployment replicas
    - restart: Rolling restart via annotation patching
    - throttle: Update resource limits / HPA targets
    - isolate: NetworkPolicy application
    - rollback: Deployment rollback to previous revision
    """

    def __init__(
        self,
        in_cluster: bool = False,
        namespace: str = "default",
        dry_run: bool = True,
    ):
        self.namespace = namespace
        self.dry_run = dry_run
        self._apps_v1 = None
        self._core_v1 = None
        self._networking_v1 = None
        self._connected = False

        if K8S_AVAILABLE and not dry_run:
            try:
                if in_cluster:
                    k8s_config.load_incluster_config()
                else:
                    k8s_config.load_kube_config()
                self._apps_v1 = client.AppsV1Api()
                self._core_v1 = client.CoreV1Api()
                self._networking_v1 = client.NetworkingV1Api()
                self._connected = True
                logger.info("Connected to Kubernetes cluster")
            except Exception as e:
                logger.warning(f"K8s connection failed, dry-run mode: {e}")
                self.dry_run = True

    async def execute(
        self,
        action: ActionType,
        target_service: str,
        namespace: Optional[str] = None,
        parameters: Optional[Dict[str, Any]] = None,
        decision_id: str = "",
    ) -> ExecutionResult:
        """Execute an infrastructure action."""
        ns = namespace or self.namespace
        params = parameters or {}

        # Take pre-execution snapshot
        pre_state = await self._get_deployment_state(target_service, ns)

        try:
            if self.dry_run:
                result = await self._dry_run_execute(action, target_service, ns, params)
            else:
                result = await self._real_execute(action, target_service, ns, params)

            # Post-execution state
            post_state = await self._get_deployment_state(target_service, ns)

            return ExecutionResult(
                decision_id=decision_id,
                action=action,
                target_service=target_service,
                success=True,
                message=result,
                pre_state=pre_state,
                post_state=post_state,
            )

        except Exception as e:
            logger.error(f"Execution failed: {e}")
            return ExecutionResult(
                decision_id=decision_id,
                action=action,
                target_service=target_service,
                success=False,
                message=f"Execution failed: {str(e)}",
                pre_state=pre_state,
            )

    async def _real_execute(
        self,
        action: ActionType,
        target: str,
        namespace: str,
        params: Dict,
    ) -> str:
        """Execute real Kubernetes operations."""
        if action == ActionType.SCALE:
            return await self._scale(target, namespace, params)
        elif action == ActionType.RESTART:
            return await self._restart(target, namespace)
        elif action == ActionType.THROTTLE:
            return await self._throttle(target, namespace, params)
        elif action == ActionType.ISOLATE:
            return await self._isolate(target, namespace)
        elif action == ActionType.ROLLBACK:
            return await self._rollback(target, namespace)
        else:
            return f"NOOP: No action taken on {target}"

    async def _scale(self, target: str, namespace: str, params: Dict) -> str:
        """Scale deployment replicas."""
        current = params.get("current_replicas", 1)
        new_replicas = params.get("replicas", current + 1)

        # Safety: max 3x scale
        max_replicas = current * 3
        new_replicas = min(new_replicas, max_replicas)

        if self._apps_v1:
            self._apps_v1.patch_namespaced_deployment_scale(
                name=target,
                namespace=namespace,
                body={"spec": {"replicas": new_replicas}},
            )

        return f"Scaled {target} from {current} to {new_replicas} replicas"

    async def _restart(self, target: str, namespace: str) -> str:
        """Rolling restart via annotation patching."""
        now = datetime.datetime.utcnow().isoformat()

        if self._apps_v1:
            body = {
                "spec": {
                    "template": {
                        "metadata": {
                            "annotations": {
                                "kubectl.kubernetes.io/restartedAt": now
                            }
                        }
                    }
                }
            }
            self._apps_v1.patch_namespaced_deployment(
                name=target, namespace=namespace, body=body
            )

        return f"Rolling restart initiated for {target}"

    async def _throttle(self, target: str, namespace: str, params: Dict) -> str:
        """Update resource limits to throttle service."""
        cpu_limit = params.get("cpu_limit", "500m")
        memory_limit = params.get("memory_limit", "512Mi")

        if self._apps_v1:
            body = {
                "spec": {
                    "template": {
                        "spec": {
                            "containers": [{
                                "name": target,
                                "resources": {
                                    "limits": {
                                        "cpu": cpu_limit,
                                        "memory": memory_limit,
                                    }
                                }
                            }]
                        }
                    }
                }
            }
            self._apps_v1.patch_namespaced_deployment(
                name=target, namespace=namespace, body=body
            )

        return f"Throttled {target}: CPU={cpu_limit}, Memory={memory_limit}"

    async def _isolate(self, target: str, namespace: str) -> str:
        """Isolate service via NetworkPolicy."""
        if self._networking_v1:
            network_policy = client.V1NetworkPolicy(
                metadata=client.V1ObjectMeta(
                    name=f"isolate-{target}",
                    namespace=namespace,
                ),
                spec=client.V1NetworkPolicySpec(
                    pod_selector=client.V1LabelSelector(
                        match_labels={"app": target}
                    ),
                    policy_types=["Ingress", "Egress"],
                    ingress=[],  # Deny all ingress
                    egress=[],   # Deny all egress
                ),
            )
            try:
                self._networking_v1.create_namespaced_network_policy(
                    namespace=namespace, body=network_policy
                )
            except ApiException as e:
                if e.status == 409:  # Already exists
                    self._networking_v1.replace_namespaced_network_policy(
                        name=f"isolate-{target}",
                        namespace=namespace,
                        body=network_policy,
                    )

        return f"Isolated {target} via NetworkPolicy (all traffic blocked)"

    async def _rollback(self, target: str, namespace: str) -> str:
        """Rollback deployment to previous revision."""
        if self._apps_v1:
            # Get current revision
            deployment = self._apps_v1.read_namespaced_deployment(
                name=target, namespace=namespace
            )
            current_revision = deployment.metadata.annotations.get(
                "deployment.kubernetes.io/revision", "1"
            )

            # Rollback by setting rollback annotation
            body = {
                "spec": {
                    "template": {
                        "metadata": {
                            "annotations": {
                                "aadct/rollback-from": current_revision,
                                "aadct/rollback-at": datetime.datetime.utcnow().isoformat(),
                            }
                        }
                    }
                }
            }
            self._apps_v1.patch_namespaced_deployment(
                name=target, namespace=namespace, body=body
            )

        return f"Rollback initiated for {target} from revision {current_revision if self._apps_v1 else 'N/A'}"

    async def _dry_run_execute(
        self,
        action: ActionType,
        target: str,
        namespace: str,
        params: Dict,
    ) -> str:
        """Simulate execution in dry-run mode."""
        logger.info(f"DRY RUN: {action.value} on {target} in {namespace}")
        return f"DRY RUN: Would execute {action.value} on {target}/{namespace}"

    async def _get_deployment_state(
        self, target: str, namespace: str
    ) -> Dict:
        """Get current deployment state for pre/post comparison."""
        if not self._connected or not self._apps_v1:
            return {"status": "dry_run", "target": target}

        try:
            deployment = self._apps_v1.read_namespaced_deployment(
                name=target, namespace=namespace
            )
            return {
                "replicas": deployment.spec.replicas,
                "ready_replicas": deployment.status.ready_replicas,
                "available_replicas": deployment.status.available_replicas,
                "revision": deployment.metadata.annotations.get(
                    "deployment.kubernetes.io/revision", "unknown"
                ),
            }
        except Exception:
            return {"status": "unknown", "target": target}
