# Leitura seletiva do Trader

O candidato usa a branch privada dedicada `trader-view`. Um commit contém `recibo_transporte.json`, `overview.json`, `index.json` e as páginas `parts/NNNNN.json`. A gravação é provisória e a política real permanece sem grants.

1. No GitHub autenticado, confirme o repositório privado, resolva a ref `refs/heads/trader-view` e fixe o SHA do commit. Use esse SHA em todas as leituras de arquivos. Se o commit estiver ausente para o run de interesse, informe a lacuna.
2. Consulte o run oficial e sua primeira tentativa pelo ID, o workflow `kraken-privado.yml` e os artefatos pelos IDs do recibo. Exija conclusão com sucesso, despacho em `main`, identidade do repositório e do commit do workflow, digests oficiais e prazos vigentes. Compare esses dados com o recibo. A partir de uma âncora independente, confirme motor, política, corte e identidade financeira esperados.
3. Leia `overview.json` para escolher famílias. Seus intervalos indicam os números das páginas. Para selecionar um campo ou verificar sua montagem, use o catálogo de `index.json` e leia apenas as páginas indicadas em `sections[label].parts`. Verifique os hashes, os tamanhos e o prazo de cada seção. Preserve motivos de indisponibilidade. A leitura seletiva de referência em Python é `trader_transport.read_committed`.

Metadados de digest da API não comprovam os bytes do ZIP original nem substituem a verificação independente V3/CR-PROOF-V1. Quando o ambiente agendado não conseguir verificar identidade, integridade ou frescor, mantenha o resultado indisponível para ação. A validação real do conector e as permissões de retenção Git permanecem etapas de release.
