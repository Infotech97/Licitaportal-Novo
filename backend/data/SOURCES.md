# Catálogos versão 2026-12-03
Municípios: snapshot completo obtido de https://servicodados.ibge.gov.br/api/v1/localidades/municipios em 2026-12-03. Atualização explícita, nunca durante build.
Modalidades: tabela de domínio Modalidade de Contratação do Manual de Integração PNCP, disponível em https://www.gov.br/pncp/pt-br/central-de-conteudo/manuais . Códigos 1–13; não depende de endpoint de catálogo inventado. Revisar contra a revisão oficial antes de atualizar CSV.
O seed grava SHA256 dos bytes de cada CSV e versão no banco. Mudança de bytes é detectada e atualiza catálogo sem remover entradas existentes.

Modalidades verificadas: Manual PNCP API Consultas versão 1.0, seção 5.2, página 6:
https://www.gov.br/pncp/pt-br/pncp/manuais/ManualPNCPAPIConsultasVerso1.0.pdf/@@display-file/file
PDF SHA256: 50ace96045a36025147a4a932ac2a13988688f284cf564a87a95a4d4bddb3df1
