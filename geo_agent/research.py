"""Offline research experiments. Inputs are assumptions, outputs are modeled scenarios."""
from functools import partial

import jax
import jax.numpy as jnp
from flax import nnx


@jax.jit
def profits(prices, costs, potential, scale):
    shares = jax.nn.softmax(-prices / scale)
    return (prices - costs) * potential * shares


@partial(jax.jit, static_argnames=("steps",))
def best_responses(prices, costs, potential, scale, steps=20):
    """Simultaneous gradient play. A trajectory does not prove equilibrium."""
    def step(p, _):
        own = jnp.diag(jax.jacrev(profits)(p, costs, potential, scale))
        updated = jnp.maximum(costs, p + scale * 0.05 * own / jnp.maximum(potential, 1))
        return updated, profits(updated, costs, potential, scale)
    return jax.lax.scan(step, prices, None, length=steps)


@jax.jit
def monte_carlo(key, demand, sigma, margin, stock, fixed):
    samples = demand + sigma * jax.random.normal(key, (4096,))
    net = jnp.clip(jnp.rint(samples), 0, stock) * margin - fixed
    return jnp.quantile(net, jnp.array([0.1, 0.5, 0.9]))


class Policies(nnx.Module):
    """Independent categorical policies for competing simulated merchants."""
    def __init__(self, agents, choices):
        self.logits = nnx.Param(jnp.zeros((agents, choices)))


def learn(prices, costs, potential, scale, rounds=32):
    """REINFORCE with a per-agent moving baseline, entirely local."""
    policies = Policies(len(costs), len(prices))
    baseline = jnp.zeros_like(costs)
    for key in jax.random.split(jax.random.key(0), rounds):
        logits = policies.logits[...]
        actions = jax.random.categorical(key, logits)
        reward = profits(prices[actions], costs, potential, scale)
        gradient = jax.nn.one_hot(actions, len(prices)) - jax.nn.softmax(logits)
        policies.logits[...] = logits + 0.03 * jnp.tanh(reward-baseline)[:, None] * gradient
        baseline = 0.9 * baseline + 0.1 * reward
    return jax.nn.softmax(policies.logits[...])


def pallas_profit(samples, stock, margin, fixed):
    """Pallas kernel with CPU interpreter for reproducible correctness checks."""
    from jax.experimental import pallas as pl
    def kernel(x, cap, unit, base, result):
        result[...] = jnp.clip(x[...], 0, cap[0]) * unit[0] - base[0]
    return pl.pallas_call(kernel, out_shape=jax.ShapeDtypeStruct(samples.shape, samples.dtype),
                          interpret=jax.default_backend() == "cpu")(
        samples, *[jnp.array([v], dtype=samples.dtype) for v in (stock, margin, fixed)])
