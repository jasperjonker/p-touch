"""Qt WebEngine needs the QtQml runtime, but the editor never loads QML plugins."""

from PyInstaller.utils.hooks.qt import add_qt6_dependencies

hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
