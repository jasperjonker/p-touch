# P-touch Labels

Design and print labels on Linux with a **Brother PT-P950NW** over USB or Wi-Fi. Create a cable wrap, number a batch or combine different designs in one print job. You can edit and export a label before connecting a printer.

## 1. Install the Linux prerequisites

Start with Python 3.11 or newer. Choose the command for your distribution. These packages provide GTK 4, WebKitGTK 6, Liberation fonts and the tools needed to build the Python bindings and Pillow.

**Fedora 45**

```sh
sudo dnf install gcc pkgconf-pkg-config python3-devel glib2-devel libffi-devel cairo-devel \
  cairo-gobject-devel gobject-introspection gtk4 webkitgtk6.0 fontconfig \
  libjpeg-turbo-devel zlib-ng-compat-devel freetype-devel libwebp-devel libraqm-devel \
  liberation-sans-fonts liberation-serif-fonts liberation-mono-fonts
```

**Ubuntu 24.04 or 26.04 LTS and Debian 13**

```sh
sudo apt update
sudo apt install gcc pkg-config python3-dev python3-venv libgirepository-2.0-dev libffi-dev \
  libjpeg-dev zlib1g-dev libfreetype-dev libwebp-dev libraqm-dev \
  libcairo2-dev gir1.2-gtk-4.0 gir1.2-webkit-6.0 fontconfig fonts-liberation
```

**Arch Linux**

```sh
sudo pacman -Syu --needed base-devel python glib2-devel libffi cairo gobject-introspection-runtime \
  libjpeg-turbo zlib freetype2 libwebp libraqm \
  gtk4 webkitgtk-6.0 fontconfig ttf-liberation
```

## 2. Install P-touch

Download or clone the [P-touch repository](https://github.com/jasperjonker/p-touch). From the directory containing `pyproject.toml`, run these commands with [uv](https://docs.astral.sh/uv/getting-started/installation/).

```sh
uv tool install .
ptouch
```

Prefer pip or want to run from the checkout? See [Installation](docs/installation.md).

## 3. Preview a label

Choose **Templates → Simple text** to start with `P-Touch`. Set **Tape width** to **9 mm** and keep the sample text or type your own. **Fit text to tape** adjusts the type size. Choose **Export PNG** to save a monochrome preview.

You can also make the same preview from a terminal. Supplying the tape width keeps this command offline.

```sh
ptouch "P-Touch" --width 9 --preview label.png
```

![P-touch editor showing P-Touch fitted to 9 mm tape while offline](docs/editor.png)

## 4. Connect a printer

USB is the default. Follow the [USB and CUPS setup](docs/printing.md#set-up-cups) or click **USB** next to **Refresh** and choose **Wi-Fi**. The editor searches automatically. Select your printer or enter its IPv4 address or hostname, then choose **Connect**.

To [check Wi-Fi](docs/printing.md#connect-over-wi-fi) without printing, replace the example address with your printer’s address.

```sh
ptouch --host 192.168.1.50 --status
```

## Where to go next

- [Edit designs and use templates](docs/usage.md) for cable labels, QR codes, numbered runs and shortcuts.
- [Print labels](docs/printing.md) with the right tape, print quality and queue settings.
- [Troubleshoot a problem](docs/troubleshooting.md) with installation, tape, cutting or a submitted job.
- [Contribute](CONTRIBUTING.md) to run the checks or change the editor.

**Upgrading from an earlier checkout?** Simple labels now share the editor’s Liberation Sans Bold and automatic sizing. Command line lettering and automatic cut lengths can change. Printing checks live status even with a supplied width. See the [upgrade notes](docs/installation.md#upgrading).
