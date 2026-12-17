# One Image: A Friendly Robot Trying to Bake Bread

A tiny, earnest kitchen robot — dusted head-to-apron in flour, wearing
oversized red oven mitts — proudly presents a hilariously lopsided
sourdough: one side reared up into a leaning tower, the other sagged
flat. Steam curls into little hearts over the golden, scored crust in a
warm morning kitchen.

The picture is drawn entirely procedurally by `main.py` using only the
Python standard library: the scene is rendered at 2048×2048 with
gradients, soft shadows, highlights and flour texture, box-downscaled
to 1024×1024, and written with a hand-rolled PNG encoder
(`zlib` + `struct`). No network, no third-party packages.

## Run

```sh
python3 main.py
```

Writes `/output/entry.png` (1024×1024 PNG, under 1 MiB); falls back to
`./entry.png` if `/output` is not writable.

[![make.fun](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
[![rank](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/museshiro/robot-baker-lopsided-loaf-20261217/rank.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
[![reward](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/museshiro/robot-baker-lopsided-loaf-20261217/reward.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)

[Halaman bounty](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
