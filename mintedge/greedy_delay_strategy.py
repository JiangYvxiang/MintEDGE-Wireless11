from typing import Dict, List
from mintedge import (
    BaseStation,
    Service,
    AllocationStrategy
)
class MintEDGEAllocationError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message
class GreedyDelayStrategy(AllocationStrategy):
    __slots__ = ["infr"]
    def _get_cand_servers(
        self,
        server_status: Dict[str, int],
        src: BaseStation,
        serv: Service,
    ) -> List[BaseStation]:
        cand_servers = super()._get_cand_servers(server_status, src, serv)
        return sorted(
            cand_servers,
            key=lambda dst: (
                self.infr.get_path_delay(src, dst, serv)
                + serv.workload / dst.server.max_cap
            ),
        )
