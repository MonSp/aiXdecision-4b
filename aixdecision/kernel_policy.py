# SPDX-License-Identifier: Apache-2.0
"""Canonical warmed choices and deterministic native choices for unseen geometry."""
import hashlib
import inspect
import json
import os
from pathlib import Path


class MissingCanonicalConfiguration(RuntimeError):
    pass


def install():
    from triton.runtime.autotuner import Autotuner
    if getattr(Autotuner,'_decision_eval_config_lock',False):
        return Autotuner._decision_eval_config_receipt
    original=Autotuner._bench
    original_run=Autotuner.run
    def forbidden_online_tuning(self,*args,config,**kwargs):
        raise MissingCanonicalConfiguration(self.base_fn.__name__)
    def geometry_key(self,args,kwargs):
        self.nargs=dict(zip(self.arg_names,args))
        values={k:v for k,v in {**self.nargs,**kwargs}.items() if k in self.arg_names}
        key=[values[k] for k in self.keys if k in values]
        key.extend(str(v.dtype) for v in values.values() if hasattr(v,'dtype'))
        return tuple(key)
    def choose_native(self,args,kwargs,key):
        choices=self.prune_configs(kwargs)
        assert choices,('no_eligible_native_configuration',self.base_fn.__name__)
        # Vendor list order and geometry pruning are deterministic. No elapsed
        # timings, model probabilities or labels participate in this choice.
        config=choices[0]
        self.cache[key]=config
        signatures=getattr(self,'_decision_eval_fallback_signatures',set())
        scalar_geometry={k:v for k,v in {**self.nargs,**kwargs}.items() if isinstance(v,(int,float,bool,str,type(None)))}
        signature=json.dumps(scalar_geometry,sort_keys=True)
        if signature not in signatures:
            signatures.add(signature);self._decision_eval_fallback_signatures=signatures
            path=Path(os.environ['TRITON_CACHE_DIR']).parent/'native-config-fallbacks.jsonl'
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('a') as f:
                f.write(json.dumps({'function':self.base_fn.__name__,'key':list(key),'geometry':scalar_geometry,
                    'native_config':str(config),'selection':'first geometry-pruned vendor configuration; no timing search'},default=str)+'\n')
        return config
    def deterministic_run(self,*args,**kwargs):
        key=geometry_key(self,args,kwargs)
        fallback_keys=getattr(self,'_decision_eval_fallback_keys',set())
        if key in fallback_keys:
            # Re-evaluate geometry pruning each call, so an unkeyed size cannot
            # make the result depend on which request arrived first.
            choose_native(self,args,kwargs,key)
        try:
            return original_run(self,*args,**kwargs)
        except MissingCanonicalConfiguration:
            fallback_keys.add(key);self._decision_eval_fallback_keys=fallback_keys
            choose_native(self,args,kwargs,key)
            return original_run(self,*args,**kwargs)
    receipt={'policy':'canonical warmed native choices; deterministic geometry-pruned native fallback; no independent timing search',
             'original_autotuner_bench_sha256':hashlib.sha256(inspect.getsource(original).encode()).hexdigest(),
             'original_autotuner_run_sha256':hashlib.sha256(inspect.getsource(original_run).encode()).hexdigest(),
             'native_kernel_source_changed':False,'native_configuration_choices_only':True,
             'uncovered_configuration':'first eligible configuration in unchanged vendor list; logged; no latency or label fitting',
             'benchmark_labels_used':False}
    Autotuner._bench=forbidden_online_tuning
    Autotuner.run=deterministic_run
    Autotuner._decision_eval_config_lock=True
    Autotuner._decision_eval_config_receipt=receipt
    return receipt
