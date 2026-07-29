from fastapi import APIRouter
from .endpoints import auth, nodes, system, vm_hosts, testbeds, vmhost_docker, containers, harbor, automation, settings, topology, filesync, gitrepo, fw_api, test_cases

api_router = APIRouter()

api_router.include_router(auth.router, tags=["auth"])
api_router.include_router(nodes.router, tags=["nodes"])
api_router.include_router(system.router, tags=["system"])
api_router.include_router(vm_hosts.router, tags=["vm-hosts"])
api_router.include_router(testbeds.router, tags=["testbeds"])
api_router.include_router(vmhost_docker.router, tags=["docker"])
api_router.include_router(containers.router, tags=["containers"])
api_router.include_router(harbor.router, tags=["harbor"])
api_router.include_router(automation.router, tags=["automation"])
api_router.include_router(settings.router, tags=["settings"])
api_router.include_router(topology.router, tags=["topology"])
api_router.include_router(filesync.router, tags=["filesync"])
api_router.include_router(gitrepo.router, tags=["git"])
api_router.include_router(fw_api.router, tags=["fw-api"])
api_router.include_router(test_cases.router, tags=["test-cases"])
