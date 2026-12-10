# Instalar o Invest POA no VPS

Pacote gerado por `bash deploy/empacotar.sh` (leva só o último commit: sem `.env`, sem banco, sem `var/`).

## Requisitos do servidor
Ubuntu 24.04 com acesso root. O instalador cuida de: Python venv, nginx, certbot, GDAL/GEOS/PROJ (o Django GIS precisa),
PostgreSQL e PostGIS. Cria só o que é do Invest POA: usuário `investpoa`, pasta `/home/investpoa/investpoa`, banco `investpoa_db`
(usuário `investpoa`, senha gerada), serviço `investpoa-gunicorn` (socket `/run/investpoa/gunicorn.sock`) e vhost `investpoa` no nginx.
Não toca nos outros sistemas, não baixa fontes públicas e não faz backup.

## Passo a passo
1. No seu computador: `bash deploy/empacotar.sh` (ou `bash deploy/empacotar.sh /caminho/do/.env-pronto` para levar o `.env` de produção com o e-mail dentro do pacote; nesse caso trate o `.tar.gz` como segredo).
2. Envie: `scp dist/investpoa-*.tar.gz root@SEU_VPS:/root/`
3. No servidor:
   ```bash
   cd /root && tar xzf investpoa-*.tar.gz && cd investpoa/deploy
   bash instalar.sh
   ```
   Sem `.env` pronto, ele usa `env.producao.exemplo` e gera `DJANGO_SECRET_KEY`, a senha do banco e o prefixo da gestão.
   Depois, preencha no `/home/investpoa/investpoa/.env` os campos de e-mail (`EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`
   ou `BREVO_API_KEY` + `INVESTPOA_BOLETIM_REMETENTE`) e `INVESTPOA_CONTATO_PRIVACIDADE`, e rode `systemctl restart investpoa-gunicorn`.
4. Usuário de gestão: `cd /home/investpoa/investpoa && runuser -u investpoa -- venv/bin/python manage.py createsuperuser`
   (endereço da gestão: `https://investpoa.com.br/<INVESTPOA_GESTAO_URL do .env>`).
5. DNS: registros A de `investpoa.com.br`, `www`, `investpoa.com` e `www.investpoa.com` para o IP do VPS. Depois:
   `bash instalar.sh --certificado SEU_EMAIL` (emite o certificado Let's Encrypt, ativa o vhost definitivo com o redirecionamento do `.com` para o `.br`).
   O certificado é pedido para `--dominio` e `www.`; para cobrir o `.com`, emita-o à parte com `certbot` incluindo os 4 nomes.
   Atrás do Cloudflare, use modo SSL *Full (strict)* e descomente as linhas `$cf_origin` em `nginx/investpoa.conf`.
6. Teste de e-mail: `cd /home/investpoa/investpoa && runuser -u investpoa -- venv/bin/python manage.py enviar_boletim --teste SEU_EMAIL`.
7. Com o HTTPS validado: `SECURE_HSTS_SECONDS=31536000` no `.env` e reinicie.

O instalador é repetível (não recria banco nem troca `.env`).

## Atualizar depois
Gere um pacote novo, envie, extraia e, dentro de `investpoa/deploy`: `bash atualizar.sh [--dry-run] [--backup] [--dados] [--sem-deps]`.
Mantém `.env`, `var/` e banco. Backup só com `--backup` (dump em `/backups/investpoa`). `--dados` recarrega `extracao/saida/*.js`.
Rollback: instale o pacote anterior com `atualizar.sh --sem-deps` (migrações não são desfeitas).

## Logs e operação
`journalctl -u investpoa-gunicorn -f` · `systemctl status investpoa-gunicorn` · `nginx -t`.
Remoção do vhost: `rm /etc/nginx/sites-enabled/investpoa && systemctl reload nginx`.
