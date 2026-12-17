# HP-OASIS — Painel de Hospital do Sul (FiveM RP)

## Configuração na Vercel

- Projeto GitHub: devmlegion/HP-OASIS; domínio: hpsul-oasis.vercel.app.
- Utilizar a raiz do repositório e o preset Other. A configuração de rotas está em `vercel.json`.
- Não enviar arquivos .env, senhas, tokens ou URLs de webhooks ao GitHub.
- Manter as variáveis de ambiente já cadastradas em Production:
  - DISCORD_CLIENT_ID, DISCORD_CLIENT_SECRET, DISCORD_REDIRECT_URI
  - DISCORD_GUILD_ID, DISCORD_ALLOWED_ROLE_ID, SESSION_SECRET
  - DISCORD_WEBHOOK_RH, DISCORD_WEBHOOK_PEDIATRIA, DISCORD_WEBHOOK_OBSTETRICIA, DISCORD_WEBHOOK_PSICOLOGIA
  - SUPABASE_URL e SUPABASE_SECRET_KEY (alternativamente SUPABASE_SERVICE_ROLE_KEY).
- URI de retorno do OAuth: https://hpsul-oasis.vercel.app/api/auth/callback
- Usar o ID do cargo Médico Administrativo. A sessão tem duração máxima de duas horas; o navegador usa cookie de sessão e marcador por aba. A restauração automática de sessões pelo navegador pode preservar esses marcadores.
- Banco: hp-oasis-db. As tabelas e funções SQL devem estar instaladas e com RLS habilitada; as chaves privadas são usadas exclusivamente no servidor. O SQL de funções está em supabase/ para referência; não é necessário reinstalá-lo se já estiver atualizado.
- Não guardar dados pessoais reais: documentos e registros destinam-se ao roleplay.

## Testes antes de liberar a equipe

1. Abrir o domínio e verificar a entrada pelo Discord; testar conta com/sem cargo e remoção do cargo.
2. Verificar a calculadora no computador, tablet e celular, os dois temas e o cálculo de repasse.
3. Gerar cada documento e segunda via; verificar qualidade, campos, assinatura e carimbos.
4. Testar dois ultrassons em pedidos distintos e a opção com/sem carteira da gestante.
5. Usar IDs fictícios para registrar e recuperar várias vacinas e consultas; confirmar histórico entre dispositivos.
6. Enviar um PDF fictício por categoria; confirmar os canais Psicologia, Obstetrícia, Pediatria e RH.
7. Conferir expiração da sessão, saída e novo login.

Os testes reais de produção dependem da publicação na Vercel e da autorização para utilizar as integrações reais.

## Recursos Humanos — SIS-HPSUL (RP)

O módulo usa o mesmo projeto Supabase e o login Discord existente. Não é necessário outro bot, projeto Vercel ou banco. O RH usa os cargos funcionais já cadastrados em `rh_cargos`, não os cargos técnicos de acesso ao painel.

Variáveis privadas de webhook na Vercel (Production):
- DISCORD_WEBHOOK_AUSENCIAS — comunicados de ausência.
- DISCORD_WEBHOOK_RH_FUNCIONAL — admissões, promoções, rebaixamentos, advertências e exonerações.
- DISCORD_WEBHOOK_SOLICITACOES_CURSOS — solicitações, agendamentos e resultados de ambos os cursos.
- DISCORD_WEBHOOK_AEROMEDICO e DISCORD_WEBHOOK_SOCORRISTA — certificados dos respectivos cursos. Aplicar rh-cursos-canais.sql antes da implantação; ativar o novo destino somente após a versão estar em produção.
- DISCORD_WEBHOOK_LABORATORIO — exames clínicos.
- As variáveis existentes dos documentos, segundas vias e financeiro permanecem.

Não compartilhar os valores dos webhooks, credenciais Discord ou chaves privadas Supabase.
Os SQLs de entrega e presença em `supabase/rh-*.sql` são referências das migrações aplicadas e devem ser executados somente se ainda não instalados.
A presença é um sinal do painel aberto, não um controle de ponto ou de atividade no FiveM. Uma mesma conta Discord ocupa uma única linha de presença; o sinal expira em até dois minutos, limitado à sessão de autenticação.
