# Licenças e componentes de terceiros

A PolyForm Noncommercial 1.0.0 em `LICENSE` aplica-se ao código e ao ícone próprios
proporcionados por este projeto. Ela não substitui as licenças abaixo.

## ExifTool 13.59

Copyright Phil Harvey. O autor disponibiliza ExifTool sob os mesmos termos do Perl:
Perl Artistic License ou GPL. Nesta distribuição, os arquivos do ExifTool são
repassados sem alterações sob a opção Artistic. A renomeação do launcher de
`exiftool(-k).exe` para `exiftool.exe` apenas evita a pausa interativa do launcher.

- Projeto: https://exiftool.org/
- Código da versão: https://github.com/exiftool/exiftool/tree/13.59
- Aviso original: `licenses/ExifTool-README.txt`
- Texto da opção Artistic: `licenses/Perl-Artistic-1.0.txt`
- Pacote Windows original: URL e SHA-256 em `exiftool.lock.json`.

A distribuição Windows inclui Strawberry Perl, DLLs e o launcher de Oliver Betz.
O launcher é CC0 conforme o `readme_windows.txt` original. Os demais componentes
mantêm as respectivas condições. O build preserva a distribuição completa dentro
do executável e copia `LICENSE`, `Licenses_Strawberry_Perl.zip` e
`readme_windows.txt` para `licenses/ExifTool-Windows` no pacote público.
Esses avisos não devem ser removidos da distribuição.

## Python, Tcl/Tk, Pillow, tkinterdnd2 e PyInstaller

O build inclui o runtime Python e Tcl/Tk; Pillow fornece prévias de imagens;
tkinterdnd2/TkDND fornece arrastar e soltar; PyInstaller empacota o executável.
O build coleta os textos de licença instalados desses componentes e os inclui
na pasta `licenses` do pacote público e dentro do executável.

- Python: https://www.python.org/psf/license/
- Tcl/Tk: https://www.tcl.tk/software/tcltk/license.html
- Pillow: https://github.com/python-pillow/Pillow
- tkinterdnd2: https://github.com/pmgagne/tkinterdnd2
- TkDND: https://github.com/petasis/tkdnd; aviso em `licenses/TkDND-license.terms`
- PyInstaller e sua exceção de distribuição: https://pyinstaller.org/en/stable/license.html

`BUILD-INFO.json` no pacote registra as versões efetivamente usadas.
Os créditos não indicam endosso do projeto pelos autores das dependências.
