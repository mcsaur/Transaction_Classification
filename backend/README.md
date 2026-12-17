# Transaction Classification: the program

The Python part: reading bank files, deciding payees and categories, and writing the clean file.

| Package | Holds | May use |
|---|---|---|
| `core` | Money, transaction numbers, text, payees, classification | Only itself and the Python standard library |
| `application` | The open session, settings, learning, export | `core` |
| `adapters` | Reading and writing files, the settings file | `core`, `application` |
| `api` | Routes for the page | `core`, `application` |

`main.py` starts and stops the program and is the only file that may use every part.

`tests/test_architecture.py` enforces this table. How to run everything: [CONTRIBUTING](../CONTRIBUTING.md).
