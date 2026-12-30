Name:           ptouch-labels
Version:        0.2.0~dev0
Release:        1%{?dist}
Summary:        Offline label editor for the Brother PT-P950NW
License:        LicenseRef-Local-Development-Build
Requires:       liberation-sans-fonts, cups-client, nss, glib2, fontconfig, freetype, dbus-libs, libstdc++, alsa-lib
Requires:       libglvnd-glx, libglvnd-egl, libglvnd-opengl, mesa-libgbm, libxkbcommon-x11
Requires:       libX11-xcb, libXfixes, libXcomposite, libXdamage, libXrandr, libXtst, libXi, libxkbfile
Requires:       xcb-util-cursor, xcb-util-keysyms, xcb-util-wm, xcb-util-image, xcb-util-renderutil
AutoReqProv:    no
%global debug_package %{nil}
%global __os_install_post %{nil}
%global _build_id_links none
%global _binary_payload w5.zstdio

%description
Local development build of the P-touch Labels editor and command line tools.
The desktop bundle includes Qt WebEngine, Python and the Liberation fonts.

%install
mkdir -p "%{buildroot}/opt" "%{buildroot}/usr/bin"
cp -a "%{bundle_root}/ptouch-labels" "%{buildroot}/opt/"
ln -s ../../opt/ptouch-labels/ptouch "%{buildroot}/usr/bin/ptouch"
ln -s ../../opt/ptouch-labels/ptouch "%{buildroot}/usr/bin/p-touch"
install -Dm644 "%{bundle_root}/ptouch-labels/ptouch-labels.desktop" \
 "%{buildroot}/usr/share/applications/ptouch-labels.desktop"
install -Dm644 "%{bundle_root}/ptouch-labels/_internal/ptouch/assets/logo.svg" \
 "%{buildroot}/usr/share/icons/hicolor/scalable/apps/ptouch-labels.svg"

%files
/opt/ptouch-labels
/usr/bin/ptouch
/usr/bin/p-touch
/usr/share/applications/ptouch-labels.desktop
/usr/share/icons/hicolor/scalable/apps/ptouch-labels.svg

%changelog
* Wed Dec 30 2026 P-touch Labels <local@localhost> - 0.2.0~dev0-1
- First local Qt desktop build.
