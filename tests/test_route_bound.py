import random
from datetime import timedelta

from brain.engine import DecisionEngine
from schema import ControlState
from sim.chennai.roads import RoadNetwork


def full_scan(network, weights, blocked):
    return min(
        (
            weights.get(edge_id, edge.travel_s) / edge.length_m
            for edge_id, (_, edge) in network.edge_index.items()
            if edge_id not in blocked
        ),
        default=0.0,
    )


def test_presorted_bound_equals_full_scan_for_weights_and_closures():
    network = RoadNetwork()
    ids = sorted(network.edge_index)
    rng = random.Random(77)
    cheapest = [edge_id for _, edge_id in network._static_rates[:200]]
    for size in (0, 1, 50, 2000, len(ids)):
        for _ in range(5):
            weights = {
                edge_id: network.edge_index[edge_id][1].travel_s * rng.uniform(0.3, 4)
                for edge_id in rng.sample(ids, size)
            }
            for blocked in (frozenset(), frozenset(rng.sample(ids, 300)), frozenset(cheapest)):
                assert network._lowest_cost_per_metre(weights, blocked) == full_scan(
                    network, weights, blocked
                )
    assert network._lowest_cost_per_metre({}, frozenset(ids)) == 0.0


def test_signal_requests_expire_on_mission_time():
    engine = DecisionEngine()
    engine.tick(0, ControlState())
    engine._signal_states(10.0, 30.0, 0.9)
    controller = next(iter(engine._controllers.values()))
    request = controller._request
    assert request is not None
    assert request.expires_at == engine._mission_time(10.0) + timedelta(seconds=90)
    assert engine._mission_time(100.0) - engine._mission_time(0.0) == timedelta(seconds=100)
