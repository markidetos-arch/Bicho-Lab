# Bicho Stats Lab · como publicar e ligar a coleta

## 1. Publicar o app (GitHub Pages)
1. Crie um repositório no GitHub (pode ser privado se seu plano permitir Pages privado; senão, público).
2. Envie todos os arquivos deste pacote mantendo as pastas (`.github/workflows/`, `coleta/`).
3. Em **Settings → Pages**, escolha *Deploy from a branch*, branch `main`, pasta `/ (root)`.
4. Abra o endereço do Pages no celular e use "Adicionar à tela inicial".

## 2. Ligar a coleta
1. Em **Settings → Actions → General → Workflow permissions**, deixe **Read repository contents** (o padrão seguro).
   O workflow pede `contents: write` só para ele mesmo; não precisa liberar nada global.
2. Na aba **Actions**, abra *Coletar resultados do bicho* e toque em **Run workflow** para testar.
3. Se der certo, aparece um commit "dados: resultados de …" com o arquivo `dados/bicho.json`.
   O app lê esse arquivo sozinho ao abrir (Ajustes → "Bancas pelo repositório").

## 3. Escolher as bancas
Edite `coleta/bancas.json`. Cada fonte é o nome da página no site depois da barra e o nome da banca no app:
```json
{ "pagina": "jogo-do-bicho-sao-paulo", "banca": "SP" }
```
A extração vira o horário (09H, 11H…), e o horário já é usado pela trava da previsão.

## O que foi feito para ser seguro
- **Sem pacotes de terceiros:** o coletor é só Python padrão; nada é instalado.
- **Ação fixada por hash:** `actions/checkout` está preso a um commit (v7.0.1), não a uma tag que pode mudar.
- **Permissão mínima:** `permissions: {}` no topo; só o job tem `contents: write`.
- **Token fora do alcance do coletor:** `persist-credentials: false`; o token só aparece no passo final de `git push`.
- **Só um site, só páginas com nome validado:** nada de URL livre; redirecionamento para outro site é bloqueado; respeita o `robots.txt`; limite de 3 MB e 20 s por página; pausa de 3 s entre páginas.
- **Validação dos dois lados:** o coletor confere data, horário, milhares e se o grupo escrito bate com a milhar (se não bater, descarta o bloco). O app confere tudo de novo e recusa nomes com caracteres estranhos.
- **Nunca sobrescreve:** extração já salva com números diferentes fica como estava, e o conflito vai para o log.
- **Falha não estraga nada:** se nenhuma página for lida, o arquivo não é tocado e a Action fica vermelha.
- **Mesmo endereço do app:** o JSON é servido pelo próprio Pages, então a CSP continua `connect-src 'self'` + as duas APIs da Federal.

## Aba Jogar (simulação de apostas)
A aba **Jogar** simula as modalidades do bicho (grupo, dezena, centena, milhar,
duque e terno de grupo; cabeça ou cercado 1º ao 5º) com geração equilibrada em
pasta fechada, pastas salvas e conferência com as premiadas na frente. É só
organização e probabilidade: o app não aposta de verdade, não paga prêmio e
mostra a chance exata e o retorno esperado de cada modalidade (a vantagem da
banca). Multiplicadores são editáveis em Ajustes, pois variam por banca.
Lotes com série e data alvo conferem sozinhos quando a extração entrar no app.

## Observações
- O GitHub pode atrasar execuções agendadas em alguns minutos, principalmente em horário de pico.
- Agendamentos param depois de 60 dias sem atividade no repositório; os commits da própria coleta costumam manter o repositório ativo. Se parar, rode uma vez manualmente.
- Se o site mudar o formato da página, o coletor passa a achar 0 extrações (sem estragar os dados). Veja o log na aba Actions.
- Confira os termos de uso do site de resultados; a coleta faz poucos acessos por dia e se identifica.
- Ao atualizar o app, suba a versão em `sw.js` (`bichostats-vN`) e em `VERSAO` no `index.html`.
- Os ícones (`icon-192.png` e `icon-512.png`) são binários: se o envio for feito por uma ferramenta que só aceita texto, suba os dois manualmente pelo GitHub (Add file → Upload files). O app abre e instala sem eles; eles só fazem falta no ícone da tela inicial.
