# How the pictures were made

    python tools/pictures.py /path/to/chrome-headless-shell

The text in a picture is exactly what the commands printed. Only the colours are added, and lines
longer than 88 characters are broken, as a terminal does. Making the environment downloads about
10 MB from PyPI.

The environment, in an empty folder:

```sh
python3 -m venv .venv
.venv/bin/pip install tach==0.35.3
.venv/bin/pip install dtach==0.31.2
```

`both-installed-light.png` and `both-installed-dark.png`:

```sh
wheelclash .venv
```

`after-uninstall-light.png` and `after-uninstall-dark.png`:

```sh
.venv/bin/pip uninstall -y dtach
.venv/bin/pip check
wheelclash .venv
echo "exit code $?"
```

`social-preview.png`, 1280 x 640, the output below the title:

```sh
.venv/bin/pip check
wheelclash .venv | head -n 6
```
