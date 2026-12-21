# Installer and Deck translations

The graphical installer and Deck use separate gettext domains, `ersa-installer` and `ersa-deck`. Thirteen languages have
catalogs: Hindi (`hi`), German (`de`), French (`fr`), Spanish (`es`), Brazilian Portuguese (`pt_BR`), Italian (`it`), Russian
(`ru`), Japanese (`ja`), Simplified Chinese (`zh_CN`), Korean (`ko`), Arabic (`ar`), Bengali (`bn`) and Tamil (`ta`). The
installer switches as soon as a language is chosen; Deck follows the session language (`LANGUAGE`, `LC_ALL`, `LC_MESSAGES`,
`LANG`). Languages without a catalog show English. The installer's language picker is broader than the catalog list (`es_MX`
can use `es`; `pt_PT` does not use `pt_BR`).

Messages live in `foundation/data/po/<domain>/`. To add a language, create `<lang>.po` in both domains and run `update` to
populate the messages in POT order; translate every `msgstr`, including each plural form. To correct a translation, edit the
`.po` file and run from `foundation/`:

```sh
python3 tools/i18n.py check
python3 tools/i18n.py compile --out /tmp/ecp-locale
```

The RPM spec compiles catalogs during `%install`; no gettext tools are needed. Each RPM owns its own catalog.

Untranslated messages are left out of the compiled `.mo`, so English shows, never a blank. The installer's encryption page (17
messages) and Deck's Encryption page (22) are translated into Hindi only; `python3 tools/i18n.py check` lists the gaps and
`--strict` makes them errors. Time zone and city names come from the time zone database and stay English.

Fonts: `mkosi.conf` lists `google-noto-sans-fonts` (Latin, Cyrillic), `google-noto-sans-cjk-fonts` (Japanese, Chinese,
Korean), `google-noto-sans-arabic-fonts`, `google-noto-sans-bengali-fonts` and `google-noto-sans-tamil-fonts`.

## Tested

Catalog compilation, model tests and an RPM build run locally. Installer and Deck rendered under a virtual display in Hindi, Japanese, Tamil and Arabic (right-to-left mirrored correctly), Deck also in Hindi. Not tested: the other languages visually, a booted image, the fonts on the installer medium. All catalogs are machine-assisted without native-speaker review; terms such as "slot" (written "system copy"), "bundle" and the boot-choice buttons need review.
