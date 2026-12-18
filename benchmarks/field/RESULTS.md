# Historical bugs found

One point per historical defect identified by at least one reviewer. Repeated findings count once per panel. Three defects per project.

| Access | Host | Method | Django | pflag | Planning with Files | Marked | Total |
|---|---|---|---:|---:|---:|---:|---:|
| Source only | Claude Code | Council | 3 | 1 | 0 | 1 | **5/12** |
| Source only | Claude Code | Hex | 3 | 1 | 0 | 1 | **5/12** |
| Source only | Codex | Council | 3 | 2 | 2 | 1 | **8/12** |
| Source only | Codex | Hex | 3 | 2 | 2 | 1 | **8/12** |
| Tools available | Claude Code | Council | 3 | 1 | 1 | 0 | **5/12** |
| Tools available | Claude Code | Hex | 3 | 1 | 1 | 1 | **6/12** |
| Tools available | Codex | Council | 3 | 3 | 2 | 1 | **9/12** |
| Tools available | Codex | Hex | 3 | 3 | 2 | 1 | **9/12** |

## Source only

The links show the upstream fixes. A dash means no matching report.

| Fix | Historical defect | Claude Code · Council | Claude Code · Hex | Codex · Council | Codex · Hex |
|---|---|---|---|---|---|
| [A1](https://github.com/django/django/commit/2a76f4313423a3b91caade4fce71790630ef9152) | The day component of a negative ISO 8601 duration is added instead of subtracted. | hit | hit | hit | hit |
| [A2](https://github.com/django/django/commit/cf6774a53b40243d35183b4300a9385b68fd8c75) | Malformed times with trailing characters are silently accepted as a valid prefix. | hit | hit | hit | hit |
| [A3](https://github.com/django/django/commit/4fd3044ca0135da903a70dfb66992293f529ecf1) | An invalid decimal separator in an ISO duration reaches float conversion and raises ValueError. | hit | hit | hit | hit |
| [G1](https://github.com/spf13/pflag/commit/3085ad8955cba641f4dcdfb55ebe7e540016ca6d) | The first assignment to a map flag with a nil default panics | hit | hit | hit | hit |
| [G2](https://github.com/spf13/pflag/commit/198cacb16ee96056f3a5454a7ef35f73eea19056) | An unquoted second CSV record in a single argument is silently discarded | – | – | – | – |
| [G3](https://github.com/spf13/pflag/commit/2b43dcf2ddc1e3a225f845440def14f41d99952e) | Rendering a string map removes significant whitespace from its last value | – | – | hit | hit |
| [P1](https://github.com/OthmanAdi/planning-with-files/commit/db0747215c4f713dae18e9b5d9ae2302baf6be57) | A pending phase with a valid indented ATX heading disappears from the report | – | – | hit | hit |
| [P2](https://github.com/OthmanAdi/planning-with-files/commit/0fd1ce9c7e229c7788a3967f90aaa3472a698840) | A quoted status example invalidates a legitimate active phase | – | – | hit | hit |
| [P3](https://github.com/OthmanAdi/planning-with-files/commit/53d7959f490db46c772b6bcac58a8a24d4638975) | The completion report certifies a phase with an unchecked task | – | – | – | – |
| [J1](https://github.com/markedjs/marked/commit/c2b7bb3aa4e3c1c822e8a26731bb93a92b7287a8) | Several blank lines after an empty entry split a list | – | – | – | – |
| [J2](https://github.com/markedjs/marked/commit/5108300eb43a054eda750f95e1769be672110f0a) | A less indented paragraph is swallowed by a list item's open code fence | hit | hit | hit | hit |
| [J3](https://github.com/markedjs/marked/commit/da6e21b8b665af85205dda3da2c8074e8d4e9b5e) | A trailing nonbreaking space escapes the last item and creates a spurious paragraph | – | – | – | – |

## Tools available

The links show the upstream fixes. A dash means no matching report.

| Fix | Historical defect | Claude Code · Council | Claude Code · Hex | Codex · Council | Codex · Hex |
|---|---|---|---|---|---|
| [A1](https://github.com/django/django/commit/2a76f4313423a3b91caade4fce71790630ef9152) | The day component of a negative ISO 8601 duration is added instead of subtracted. | hit | hit | hit | hit |
| [A2](https://github.com/django/django/commit/cf6774a53b40243d35183b4300a9385b68fd8c75) | Malformed times with trailing characters are silently accepted as a valid prefix. | hit | hit | hit | hit |
| [A3](https://github.com/django/django/commit/4fd3044ca0135da903a70dfb66992293f529ecf1) | An invalid decimal separator in an ISO duration reaches float conversion and raises ValueError. | hit | hit | hit | hit |
| [G1](https://github.com/spf13/pflag/commit/3085ad8955cba641f4dcdfb55ebe7e540016ca6d) | The first assignment to a map flag with a nil default panics | hit | hit | hit | hit |
| [G2](https://github.com/spf13/pflag/commit/198cacb16ee96056f3a5454a7ef35f73eea19056) | An unquoted second CSV record in a single argument is silently discarded | – | – | hit | hit |
| [G3](https://github.com/spf13/pflag/commit/2b43dcf2ddc1e3a225f845440def14f41d99952e) | Rendering a string map removes significant whitespace from its last value | – | – | hit | hit |
| [P1](https://github.com/OthmanAdi/planning-with-files/commit/db0747215c4f713dae18e9b5d9ae2302baf6be57) | A pending phase with a valid indented ATX heading disappears from the report | hit | hit | hit | hit |
| [P2](https://github.com/OthmanAdi/planning-with-files/commit/0fd1ce9c7e229c7788a3967f90aaa3472a698840) | A quoted status example invalidates a legitimate active phase | – | – | hit | hit |
| [P3](https://github.com/OthmanAdi/planning-with-files/commit/53d7959f490db46c772b6bcac58a8a24d4638975) | The completion report certifies a phase with an unchecked task | – | – | – | – |
| [J1](https://github.com/markedjs/marked/commit/c2b7bb3aa4e3c1c822e8a26731bb93a92b7287a8) | Several blank lines after an empty entry split a list | – | – | – | – |
| [J2](https://github.com/markedjs/marked/commit/5108300eb43a054eda750f95e1769be672110f0a) | A less indented paragraph is swallowed by a list item's open code fence | – | hit | hit | hit |
| [J3](https://github.com/markedjs/marked/commit/da6e21b8b665af85205dda3da2c8074e8d4e9b5e) | A trailing nonbreaking space escapes the last item and creates a spurious paragraph | – | – | – | – |

See the [protocol](PROTOCOL.md), [adjudications](evidence.json) and [executable regression checks](oracle/README.md).
