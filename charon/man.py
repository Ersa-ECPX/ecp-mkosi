"""The manual page, generated from the argument parser and the command texts (so it matches --help)."""
import sys
from datetime import date


def esc(text):
    return text.replace("\\", "\\\\").replace("-", "\\-")


def write(parser, commands, description, epilog, output):
    sub = next(a for a in parser._actions if a.dest == "cmd")
    out = ['.TH CHARON 1 "%s" "Ersa Compute Platform" "Ersa Compute Platform"' % date.today().isoformat(),
           ".SH NAME", "charon \\- build Ersa Compute Platform images",
           ".SH SYNOPSIS", ".B charon", ".I COMMAND", "[ARGUMENTS]",
           ".SH DESCRIPTION", esc(description),
           ".SH COMMANDS"]
    for name, (summary, text, examples) in commands.items():
        sp = sub.choices[name]
        out += [".TP", ".B " + esc(name), esc(summary) + "."]
        out += [".PP", esc(text).replace("\\n", "\n")]
        for act in sp._actions:
            if act.option_strings and "-h" not in act.option_strings:
                flag = ", ".join(act.option_strings) + (f" {act.metavar}" if act.metavar else "")
                out += [".RS", ".TP", ".B " + esc(flag), esc(act.help or ""), ".RE"]
        out += [".PP", "Examples:"] + [".br\n.nf\n" + esc(e) + "\n.fi" for e in examples]
    out += [".SH ENVIRONMENT"]
    block = epilog.split("environment:\n", 1)[1].split("\n\nsee also", 1)[0]
    for line in block.splitlines():
        key, _, text = line.strip().partition("  ")
        out += [".TP", ".B " + esc(key.strip()), esc(text.strip())]
    out += [".SH FILES", ".TP", ".B devices/DEVICE/device.toml", "The device description every value comes from.",
            ".TP", ".B out/config/DEVICE/", "Rendered fragments (git-ignored).",
            ".TP", ".B flash/DEVICE/", "Output of boot\\-files.",
            ".SH SEE ALSO", "docs/charon.md, devices/README.md"]
    text = "\n".join(out) + "\n"
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text)
        print(f"wrote {output}")
    else:
        sys.stdout.write(text)
