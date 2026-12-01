# Contributing and Reporting Issues / Contribuir e Relatar Problemas

## Reporting Bugs (English)

Open an Issue including the program version, Windows version, steps to reproduce, expected vs. actual result, and any error message. Use sample images with no personal data. Do not publish your full configuration file or private images.

## Code Contributions

Open a pull request explaining the problem, your change, and how it was tested. Run the unit tests and Windows build check:

```bat
py -3.11 -m unittest discover -s tests -v
```

Project-authored code uses **PolyForm Noncommercial License 1.0.0** ([LICENSE](LICENSE)); do not copy code with incompatible terms. Proposed contributions must be distributable under the project license. Preserve all third-party credits and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Contributing Translations (`locales/`)

English (`locales/en.json`) is the base and fallback catalog. Any missing key in another locale automatically falls back to English.

To add or update a translation:

1. Copy `locales/en.json` to `locales/<bcp47-code>.json` (for example, `locales/es.json` or `locales/pt-BR.json`).
2. Update the `_meta` block (`code`, `name`, `native_name`) for your language.
3. Translate the string values while keeping all format placeholders (such as `{n}`, `{name}`, `{path}`, `{exc}`) and ExifTool tag names intact.
4. Keep `locales/en.json` as the reference for keys; do not rename keys without updating all locales and `exif_gui.py`.
5. Test your locale by switching language in **Options → Language**, or by setting `"language": "<bcp47-code>"` in `exif_gui_config.json`, and running `py -3.11 -m unittest discover -s tests -v`.

Translations submitted to this repository are distributed under the project license ([LICENSE](LICENSE)).

---

## Português (Brasil)

Para um erro, abra uma Issue com a versão do programa, Windows, passos para reproduzir, resultado esperado e mensagem de erro. Use imagens de exemplo sem dados pessoais. Não publique sua configuração completa nem imagens privadas.

Para alterações de código, abra um pull request explicando o problema, a mudança e como foi testada. Execute os testes e a compilação no Windows.

Para contribuir com traduções, copie `locales/en.json` para `locales/<codigo-bcp47>.json`, atualize o bloco `_meta`, traduza os valores mantendo os placeholders (`{n}`, `{name}`, etc.) intactos e execute os testes (`unittest`).

O código próprio e as traduções usam PolyForm Noncommercial 1.0.0; não copie código com termos incompatíveis. As contribuições propostas devem poder ser distribuídas nos termos do projeto. Preserve os créditos de terceiros.
