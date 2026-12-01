# ExifTool GUI

<img src="assets/app.png" width="96" alt="Ícone de fotografia com etiqueta de metadados">

Interface em português para consultar, editar e organizar metadados com o ExifTool.
Projeto independente, sem afiliação com Phil Harvey ou com o projeto ExifTool.

**Versão de teste: 1.6.0-beta.1 · Windows x64 · PolyForm Noncommercial 1.0.0**

## Baixar e testar

1. Abra a seção **Releases** deste repositório.
2. Baixe `ExifToolGUI-1.6.0-beta.1-windows-x64.zip`, anexado à versão de teste.
   O botão **Code → Download ZIP** baixa o código, não o programa compilado.
3. Extraia o pacote em uma pasta sua, como `Documentos\ExifToolGUI`.
4. Abra `ExifToolGUI.exe`. Não é necessário instalar Python, Perl ou ExifTool.

O ExifTool já está embutido. Na inicialização, os componentes são extraídos
para uma pasta temporária. O programa não exige instalação nem administrador.
A versão distribuída não tem assinatura digital de editor.

Teste primeiro com cópias dos seus arquivos e mantenha a opção de backup ativada.
Esta é uma versão beta: o fluxo de compilação foi preparado para Windows x64;
Windows 10/11 x64 são os alvos, não uma garantia de teste em todas as versões.
Não há pacote para macOS ou Linux nesta versão.

## Recursos

- Adicionar arquivos e pastas, inclusive por arrastar e soltar.
- Editar campos comuns e consultar todas as tags disponíveis.
- Renomear arquivos individualmente ou em lote, com prévia.
- Salvar, recarregar, clonar metadados e ajustar datas.
- Limpar GPS, metadados de IA/C2PA ou executar limpeza profunda.
- Verificar os metadados retornados pelo ExifTool após as operações.
- Copiar/exportar dados em JSON, CSV e TXT; selecionar várias tags.
- Consultar cabeçalhos e valores sem decodificadores adicionais, com rolagem
  horizontal e quebra de linha opcional.
- Usar presets, tema claro/escuro, registro de operações e a aba Scripts (IA).

A aba Scripts permite executar comandos e código fornecidos pelo usuário.
Ela não é um ambiente isolado; revise o código antes de executá-lo.
O botão Verificar consulta metadados: não valida assinaturas C2PA ou autoria.
Remover metadados não equivale a garantir anonimização de todos os formatos.

## Configuração

O programa salva `exif_gui_config.json` ao lado do executável quando a pasta
permite escrita. Caso contrário, usa `%APPDATA%\ExifToolGUI`.
Não é necessário executá-lo como administrador para salvar preferências.
Configurações pessoais e caminhos de arquivos não fazem parte do repositório.

## Compilar

Requisitos: **Windows x64, Python 3.11 x64 com o launcher `py` e acesso à internet**.

```bat
build.bat
```

O script cria `.venv`, instala `requirements.txt`, baixa o ExifTool, verifica
SHA-256, extrai em uma pasta temporária de build, executa os testes e compila.
Não é preciso colocar o ExifTool manualmente na pasta do projeto.

Saídas:

- `dist/ExifToolGUI.exe`
- `dist/ExifToolGUI-1.6.0-beta.1-windows-x64.zip` — pacote público com licenças.
- `dist/SHA256SUMS.txt` — hash do ZIP.

Distribua o ZIP completo para manter as licenças acessíveis.
A compilação fixa as dependências diretas, mas não promete arquivos binários
idênticos byte a byte entre máquinas.

## Download verificado do ExifTool

`exiftool.lock.json` registra a versão **13.59**, o endereço do projeto no
SourceForge e o SHA-256 esperado. O build não procura automaticamente a versão
mais recente. O arquivo em `.cache` também é verificado em cada execução.
Se o hash divergir, a compilação para; não há opção para ignorar a verificação.

Para atualizar, revise a nova distribuição oficial, confirme sua versão e seu
hash por uma fonte confiável, atualize o manifesto e execute os testes.
O hash deste projeto fixa os bytes revisados; ele não é uma assinatura do autor.

## Testes e integração contínua

```bat
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

O workflow em `.github/workflows/build.yml` compila em Windows, testa o programa
e disponibiliza o ZIP como artefato do GitHub Actions. Ele **não publica Releases**.
Para publicar uma versão de teste, siga [PUBLISHING.md](PUBLISHING.md).

## Licença e créditos

O código próprio, os scripts e o ícone deste projeto são disponibilizados sob
[PolyForm Noncommercial License 1.0.0](LICENSE). O uso deve respeitar as finalidades
permitidas nessa licença; ela não concede autorização geral para uso comercial.
Este projeto é **código disponível para uso não comercial**, não uma licença
open source sem restrição de finalidade.

O ExifTool e as demais dependências mantêm suas próprias licenças. A restrição
não comercial da interface não altera os direitos sobre esses componentes.
Leia [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

- [ExifTool, por Phil Harvey](https://exiftool.org/)
- [Distribuição Windows, por Oliver Betz](https://oliverbetz.de/pages/Artikel/ExifTool-for-Windows)
- [Pillow](https://python-pillow.github.io/), [tkinterdnd2](https://github.com/pmgagne/tkinterdnd2)
  e [PyInstaller](https://pyinstaller.org/)

Para relatar problemas, use as Issues e as orientações de [CONTRIBUTING.md](CONTRIBUTING.md).

## Doações

Se quiser apoiar esta ferramenta ou meus próximos projetos, [você pode contribuir pelo Ko-fi](https://ko-fi.com/satls).
