# Multimedia, hardware video decode and fonts

## What the image contains

From openSUSE's own repository:

- **Audio:** MP3 (lame, mpg123), AAC (fdk-aac, faad2), Opus, Vorbis, FLAC, Speex.
- **Video:** VP8/VP9, AV1 (dav1d, aom, SVT-AV1), Theora.
- **Images and subtitles:** WebP, HEIF, JPEG XL, libass.
- **Frameworks:** GStreamer good, good-extra, bad, ugly and libav plugins, and FFmpeg.
- **Hardware decode and encode:** VA-API (`Mesa-libva`, `intel-media-driver`, `libva-utils`), the VDPAU bridge, Intel oneVPL.

openSUSE's FFmpeg has no H.264, H.265 or AAC decoding; the full set is an optional bundle.

## Full codecs

```
foundation compat install @codecs
```

Installs the `codecs` bundle ([repositories and bundles](repositories-and-bundles.md)) as one system extension: Packman's full
FFmpeg libraries (replacing the base's, for every FFmpeg major version the base has), x264, x265, de265 and the
patent-encumbered GStreamer plugins. It shows a notice, asks before enabling the Packman repository and downloads straight
from Packman; the packages are never part of the image. Checking that these codecs are allowed where you live is up to you.
Flatpak applications are unaffected ([applications](applications.md)).

## Fonts

Noto fonts cover every script the installer's language list and greeting use (about 300 MB): CJK, Thai, Lao, Khmer, Myanmar,
the Indic scripts, Arabic (covers Persian and Urdu), Hebrew, Armenian, Georgian, Ethiopic, symbols and math. The font cache is
built at image build and rebuilt on first boot of an installed system (`ersa-var-init.service`), because `/var` starts empty.
Interface and monospace fonts are in [branding](branding.md).

## Limits

- Full codecs need network and Packman; offline machines get the limited set.
- Hardware decode depends on the GPU driver and the application.
- Tibetan has no Noto package in the repository and is not covered.

See also: [repositories and bundles](repositories-and-bundles.md), [installer](installer-app.md).

## Tested

The package list builds, and the `@codecs` bundle was built and checked in a container against the live repositories. Not tested: video playback after `@codecs`, hardware decode on a real GPU, rendering of the added fonts.
