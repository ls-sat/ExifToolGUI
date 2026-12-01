# Verificações desta entrega

- Download real do ZIP oficial do ExifTool 13.59 e verificação SHA-256.
- Compilação em ambiente Python 3.11 x64 isolado, sem os pacotes dos decodificadores removidos.
- Nove testes aprovados: integridade/cache de download, extração e caminhos inseguros,
  serialização, ações principais, ausência dos decodificadores e interface de cabeçalhos.
- Carregamento do ícone próprio e alternância da quebra de linha/rolagem horizontal.
- Abertura do executável empacotado em uma pasta separada e com PATH reduzido ao Windows.
- Conferência do conteúdo público, das licenças e do checksum do ZIP.

Não foi feito teste em máquina virtual limpa nem em todas as versões do Windows.
O workflow do GitHub Actions foi preparado, mas ainda não executado no GitHub.
Os testes não cobrem todos os formatos ou todas as operações de edição do ExifTool.
