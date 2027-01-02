"""Scripted notebook roles. Never load credentials or contact a model server."""
from observatory import incremental, model_routes


class ScriptedRoutes:
    def __init__(self, profile, interpreter, reflector, callback):
        self.llama_origin = profile.url
        self.callback = callback
        settings = model_routes.Generation(context=profile.context, tokens=profile.tokens,
                                           timeout=profile.timeout, temperature=profile.temperature)
        local = 'llama/' + profile.model
        bindings = dict(interpretation=interpreter, organization=interpreter,
                        reflection=reflector or interpreter, evidence_review=reflector or local,
                        consolidation=reflector or interpreter)
        self.roles = {}
        for area in model_routes.AREAS:
            provider, _, model = bindings.get(area, local).partition('/')
            limits = model_routes.Embedding() if area == 'embedding' else settings
            self.roles[area] = model_routes.Role(area=area, provider=provider, model=model, settings=limits)

    def generate(self, role, profile, prompt, payload, schema):
        if self.callback is None:
            raise AssertionError(f'Unscripted generation: {role.area}')
        return self.callback(role, prompt, payload, schema)


def models(profile, interpreter='llama/local', reflector=None, *, policy=None, generate=None, **options):
    routes = ScriptedRoutes(profile, interpreter, reflector, generate)
    limit = options.pop('reflection_limit', None)
    if limit is not None and policy is not None:
        raise ValueError('Choose one reflection budget')
    if policy is None:
        policy = incremental.Policy() if limit is None else incremental.Policy(max_calls=limit)
    return incremental.Models(interpreter=routes.roles['interpretation'], profile=profile,
                              routes=routes, policy=policy, **options)
