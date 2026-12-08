[% for monitor in render_ctx.monitors %]hl.monitor({ output = "@{ monitor.output }@", mode = "@{ monitor.mode }@", position = "@{ monitor.x }@x@{ monitor.y }@", scale = @{ monitor.scale }@ })
[% endfor %]
