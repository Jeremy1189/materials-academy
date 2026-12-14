"""Stochastic KMC on an explicitly validated, finite atomic-state catalog."""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy
import numpy as np

KB_EV_K = 8.617333262145e-5


class AtomicCatalogKMC:
    def __init__(self, states, events, temperature_k, seed=0, checkpoint=None):
        self.states = {str(k): np.asarray(v, dtype=float).copy() for k, v in states.items()}
        if not self.states or any(not isinstance(k, str) for k in states):
            raise ValueError('Atomic catalog needs named coordinate states')
        shapes = {v.shape for v in self.states.values()}
        if len(shapes) != 1 or any(v.ndim != 2 or v.shape[1] != 3 or not np.all(np.isfinite(v)) for v in self.states.values()):
            raise ValueError('Atomic coordinate states must be finite matching (N,3) arrays')
        self.events = deepcopy(events)
        if len({e['id'] for e in events})!=len(events):
            raise ValueError('Atomic event IDs must be unique')
        self.temperature = float(temperature_k)
        if not np.isfinite(self.temperature) or self.temperature <= 0:
            raise ValueError('KMC temperature must be finite and positive')
        self.fingerprint = hashlib.sha256(json.dumps({'states': {k: v.tolist() for k, v in self.states.items()},
                                                     'events': events, 'temperature': self.temperature}, sort_keys=True).encode()).hexdigest()
        for event in events:
            if event.get('accepted_for_kmc') is not True:
                raise ValueError('Unvalidated atomic event rejected by KMC admission gate')
            if event['source'] not in self.states or event['target'] not in self.states:
                raise ValueError('Atomic event must connect stored coordinate states')
            if not np.isfinite(event['barrier_ev']) or event['barrier_ev'] < 0:
                raise ValueError('Atomic barrier must be finite and nonnegative')
            if not np.isfinite(event['prefactor_hz']) or event['prefactor_hz'] <= 0:
                raise ValueError('Atomic event prefactor must be finite and positive')
        self.rng = np.random.default_rng(seed)
        self.state = next(iter(self.states))
        self.time_s = 0.
        self.steps = 0
        if checkpoint:
            if checkpoint['fingerprint'] != self.fingerprint:
                raise ValueError('Atomic KMC checkpoint catalog mismatch')
            self.state = checkpoint['state']; self.time_s = checkpoint['time_s']; self.steps = checkpoint['steps']
            self.rng.bit_generator.state = checkpoint['rng_state']

    def step(self):
        outgoing = [e for e in self.events if e['source'] == self.state]
        if not outgoing:
            return None
        log_rates = np.asarray([np.log(e['prefactor_hz']) - e['barrier_ev'] / (KB_EV_K * self.temperature) for e in outgoing])
        maximum = log_rates.max()
        weights = np.exp(log_rates - maximum)
        total = float(np.exp(maximum) * weights.sum())
        if not np.isfinite(total) or total <= 0:
            raise ValueError('Atomic total rate is not representable; change declared temperature/catalog')
        chosen = int(np.searchsorted(np.cumsum(weights), self.rng.random() * weights.sum(), side='right'))
        event = outgoing[chosen]
        waiting = -np.log(max(self.rng.random(), np.finfo(float).tiny)) / total
        before = self.state
        self.state = event['target']; self.time_s += float(waiting); self.steps += 1
        return {'step': self.steps, 'source': before, 'target': self.state, 'event_id': event['id'],
                'waiting_time_s': float(waiting), 'time_s': self.time_s, 'total_rate_hz': total,
                'coordinates': self.states[self.state].copy()}

    def checkpoint(self):
        return {'schema': 'mlkmc.atomic-catalog.checkpoint.v1', 'fingerprint': self.fingerprint,
                'state': self.state, 'time_s': self.time_s, 'steps': self.steps, 'rng_state': self.rng.bit_generator.state}

    def extend_catalog(self, states, events):
        """Append proven states/events without resetting the stochastic stream.

        Existing coordinates and event records are immutable. Historical step
        ledgers must record the outgoing event IDs used at that sampling time.
        """
        for key,value in self.states.items():
            if key not in states or not np.array_equal(value,states[key]):
                raise ValueError('Catalog extension changed an existing coordinate state')
        incoming={e['id']:e for e in events}
        if any(e['id'] not in incoming or incoming[e['id']]!=e for e in self.events):
            raise ValueError('Catalog extension changed an existing event')
        replacement=AtomicCatalogKMC(states,events,self.temperature)
        replacement.state=self.state;replacement.time_s=self.time_s;replacement.steps=self.steps
        replacement.rng.bit_generator.state=self.rng.bit_generator.state
        self.__dict__.update(replacement.__dict__)
