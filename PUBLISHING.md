# Publicar no GitHub

1. Crie um repositório público, sem adicionar outro README ou LICENSE pelo site.
2. Envie os arquivos deste projeto, incluindo `.github`, `.gitignore` e LICENSE.
   Não envie `.venv`, `.cache`, `build`, `dist`, configurações pessoais ou imagens.
3. Na aba Actions, confira o resultado de **Windows build**. O workflow só gera
   artefatos; não publica uma versão automaticamente.
4. Crie uma Release com a tag `v1.6.0-beta.1`, marque **Set as a pre-release** e
   anexe o ZIP de Windows e `SHA256SUMS.txt` gerados pelo mesmo build.
5. Use `CHANGELOG.md` como base das notas e mantenha o aviso de versão beta.

Para quem quer testar, indique a seção Releases. O ZIP automático de código
fornecido pelo GitHub não contém o executável pronto.

## Antes da primeira publicação

- Confira os créditos e a licença PolyForm Noncommercial 1.0.0 escolhida.
- Verifique que a conta proprietária do repositório representa o responsável
  pela oferta do código sob essa licença.
- Teste em Windows x64 sem Python e sem ExifTool instalados. Esse teste em máquina
  limpa ainda precisa ser feito; o teste local não comprova essa condição.
- Confira edição, backup, renomeação, limpeza, arrastar e soltar e caminhos com
  espaços/acentos usando cópias de arquivos.
- Se futuramente assinar digitalmente o .exe, refaça o ZIP e seu SHA-256.

Conferência do ZIP no PowerShell:

```powershell
Get-FileHash .\ExifToolGUI-1.6.0-beta.1-windows-x64.zip -Algorithm SHA256
```

Compare o resultado com `SHA256SUMS.txt` da mesma Release.

## Uma nova versão

Atualize APP_VERSION em exif_gui.py, a versão usada em scripts/build.py,
os nomes documentados e CHANGELOG.md. Para mudar o ExifTool, atualize também
exiftool.lock.json depois de revisar o download oficial. Execute build.bat
novamente e publique os arquivos da nova compilação juntos.
