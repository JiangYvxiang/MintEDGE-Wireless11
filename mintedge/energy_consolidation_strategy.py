"""Energy-aware server consolidation allocation strategy.

The default MintEDGE strategy keeps every deployed edge server switched on.
This strategy instead starts each allocation interval with servers disabled,
reuses already selected servers first, and only activates another server when
the active set cannot route the remaining requests.
"""

import itertools
from collections import defaultdict
from typing import Dict, List, Set

import settings

from .allocation_strategy import AllocationStrategy, MintEDGEAllocationError
from .infrastructure import BaseStation
from .services import Service


class EnergyConsolidationStrategy(AllocationStrategy):
    """Route work to as few deadline-feasible servers as possible.

    An already-active server has no additional idle-power cost, so it is always
    considered before a sleeping server.  When another server is necessary,
    the strategy chooses the one with the smallest estimated incremental
    energy over ``ENERGY_CONSOLIDATION_HORIZON`` seconds.
    """

    __slots__ = ()

    def get_allocation(self, demand_matrix: Dict[str, Dict[str, int]]):
        infr = self.infr
        assig_matrix = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))

        # A server is enabled only after the currently active set cannot serve
        # a deadline-feasible request group.
        server_status = {bs.name: 0 for bs in infr.bss.values()}
        used_cap = {bs_name: 0 for bs_name in infr.bss}

        total_capacity = sum(
            bs.server.max_cap for bs in infr.bss.values() if bs.server is not None
        )
        total_demand = sum(
            serv.workload * demand_matrix[bs][serv.name]
            for bs in infr.bss
            for serv in infr.services.values()
        )
        if total_demand > total_capacity:
            raise MintEDGEAllocationError("Not enough capacity")

        # Serve large CPU demands first.  This reduces needless activations
        # caused by small request groups occupying the best shared server.
        request_groups = sorted(
            itertools.product(infr.bss.values(), infr.services.values()),
            key=lambda item: demand_matrix[item[0].name][item[1].name]
            * item[1].workload,
            reverse=True,
        )

        for src, serv in request_groups:
            req_to_route = demand_matrix[src.name][serv.name]
            if req_to_route == 0:
                continue

            # First consolidate onto servers that this allocation has already
            # turned on.  Their idle cost is already being paid.
            active_candidates = self._get_cand_servers(server_status, src, serv)
            active_candidates = sorted(
                active_candidates,
                key=lambda dst: self._operating_energy_per_request(src, dst, serv),
            )
            assig_matrix, req_to_route, used_cap, _ = self._route(
                active_candidates,
                src,
                serv,
                req_to_route,
                demand_matrix,
                assig_matrix,
                used_cap,
            )

            # If active servers are insufficient, enable one sleeping,
            # deadline-feasible server at a time.  A failed candidate is kept
            # off and is not reconsidered for this request group.
            tried_servers: Set[str] = set()
            while req_to_route > 0:
                inactive_candidates = [
                    dst
                    for dst in self._get_all_cand_servers(src, serv)
                    if server_status[dst.name] == 0 and dst.name not in tried_servers
                ]
                if not inactive_candidates:
                    break

                dst = min(
                    inactive_candidates,
                    key=lambda candidate: self._activation_energy_per_request(
                        src, candidate, serv, req_to_route
                    ),
                )
                tried_servers.add(dst.name)
                server_status[dst.name] = 1

                before = req_to_route
                assig_matrix, req_to_route, used_cap, _ = self._route(
                    [dst],
                    src,
                    serv,
                    req_to_route,
                    demand_matrix,
                    assig_matrix,
                    used_cap,
                )

                # Do not leave a server on when this source could not assign
                # even one request to it (e.g. a saturated link).
                if req_to_route == before:
                    server_status[dst.name] = 0

        # A server with no allocated workload is switched off, including a
        # server that was tried but could not receive any request.
        for bs_name in server_status:
            server_status[bs_name] = int(used_cap[bs_name] > 0)

        alloc_matrix = self._calculate_cpu_alloc_matrix(
            demand_matrix, assig_matrix, infr
        )
        return server_status, assig_matrix, alloc_matrix

    def _get_all_cand_servers(
        self, src: BaseStation, serv: Service
    ) -> List[BaseStation]:
        """Return deadline-feasible candidates regardless of on/off state."""
        all_servers_on = {
            bs.name: int(bs.server is not None) for bs in self.infr.bss.values()
        }
        return super()._get_cand_servers(all_servers_on, src, serv)

    def _operating_energy_per_request(
        self, src: BaseStation, dst: BaseStation, serv: Service
    ) -> float:
        """Energy of serving one request on an already-active server."""
        path = self.infr.paths[(src.name, dst.name)]
        compute_energy = serv.workload * dst.server.op_energy
        network_energy = (
            serv.input_size + serv.output_size
        ) * self.infr.get_path_sigma(path)
        return (
            settings.ENERGY_CONSOLIDATION_COMPUTE_WEIGHT * compute_energy
            + settings.ENERGY_CONSOLIDATION_NETWORK_WEIGHT * network_energy
        )

    def _activation_energy_per_request(
        self,
        src: BaseStation,
        dst: BaseStation,
        serv: Service,
        pending_requests: int,
    ) -> float:
        """Include the server's estimated idle energy when waking it up."""
        idle_energy = (
            dst.server.idle_power
            * settings.ENERGY_CONSOLIDATION_HORIZON
            / max(pending_requests, 1)
        )
        return (
            settings.ENERGY_CONSOLIDATION_IDLE_WEIGHT * idle_energy
            + self._operating_energy_per_request(src, dst, serv)
        )
