# Instalar e atualizar o Invest POA no VPS (pelo git)

O código vai por **commit**: o VPS faz `git pull` do GitHub com uma chave de deploy somente leitura. Dados e segredos nunca vão no git (o `.env` nasce no servidor).

## Layout no servidor
Usuário `investpoa` · código `/home/investpoa/investpoa` (venv em `venv/`, `.env` modo 600) · banco `investpoa_db` (PostGIS, dono `investpoa`)
· serviços `investpoa-gunicorn` (socket `/run/investpoa/gunicorn.sock`), `investpoa-celery` (worker) e `investpoa-celerybeat` (agendador); fila no Redis local, db 11 (`INVESTPOA_REDIS_URL`) · vhost nginx `investpoa` · backups (só sob pedido) em `/backups/investpoa`.
Domínio principal `investpoa.com.br`; `investpoa.com` e `www` só redirecionam. Atrás do Cloudflare (SSL **Full (strict)**; trava `$cf_origin` já no vhost).

## Primeira instalação (root)
1. Commit e push na `main` (o servidor só enxerga o que está no GitHub).
2. Envie só o instalador: `scp deploy/instalar.sh root@SEU_VPS:/root/`
3. `bash /root/instalar.sh` — na primeira vez ele instala os pacotes (git, GDAL/GEOS, PostgreSQL+PostGIS, nginx, certbot), cria o usuário
   e **imprime a chave pública**: cadastre em GitHub › FabricioLealRS/investpoa › Settings › Deploy keys (**sem** write access) e rode de novo.
4. Na segunda rodada ele clona, cria o `.env` (completa chave, banco, hosts, URL pública, gestão e SMTP padrão), cria o banco com PostGIS,
   instala dependências, migra, carrega `extracao/saida/*.js`, coleta estáticos, sobe o gunicorn e põe o nginx.
   Para usar um `.env` seu: `bash instalar.sh --env /root/meu.env` (valores vazios são completados).
5. Usuário de gestão: `cd /home/investpoa/investpoa && runuser -u investpoa -- venv/bin/python manage.py createsuperuser`
   (endereço: `https://investpoa.com.br/<INVESTPOA_GESTAO_URL do .env>`).
6. Certificado (DNS já no Cloudflare apontando para o VPS): `bash /home/investpoa/investpoa/deploy/instalar.sh --certificado SEU_EMAIL`
   (cobre `.com.br`, `www`, `.com` e `www.com`; `--sem-com` tira os dois últimos). Se a validação falhar, desligue "Always Use HTTPS" por uns minutos.
7. E-mail: preencha `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` e `DEFAULT_FROM_EMAIL` (ou `BREVO_API_KEY` + `INVESTPOA_BOLETIM_REMETENTE`) e
   `INVESTPOA_CONTATO_PRIVACIDADE` no `.env`; `systemctl restart investpoa-gunicorn`; teste:
   `runuser -u investpoa -- venv/bin/python manage.py enviar_boletim --teste SEU_EMAIL`.
8. Com o HTTPS validado: `SECURE_HSTS_SECONDS=31536000` no `.env` e reinicie.

O instalador é repetível: não recria banco, não troca `.env`, pula a carga se o banco já tem dados.

A inscrição pública, o boletim e o formulário de contato usam o mesmo envio de e-mail. A inscrição só entra nos disparos após confirmação, e a resposta ao contato vai para o endereço informado por quem escreveu.

## Atualizar (sempre por commit)
`git push origin main` e, no VPS: `bash /home/investpoa/investpoa/deploy/deploy.sh` — ou pela chave `vps-deploy`: `ssh vps-deploy atualizar investpoa`.

Ações: `atualizar` (padrão), `status`, `rollback`, `backup`. Opções: `--backup`, `--sem-pull`, `--sem-deps`, `--sem-migrate`, `--sem-static`,
`--sem-restart`, `--rapido` (= sem deps, migrate e static), `--dados` (recarrega `extracao/saida/*.js`; só pelo script, não pelo despachante), `--dry-run`.
Mudou `static/`? Não use `--sem-static` nem `--rapido`.
**Backup só sob pedido**: nunca é feito sem `--backup` (ou a ação `backup`, dump `pg_dump -Fc` em `/backups/investpoa`, mantém 3 do pré-deploy).
Com migração pendente o script só avisa. Rollback: `deploy.sh rollback` (migrações não são desfeitas).

## Atualização automática dos dados
Não há envio manual de arquivos. Todo dia às 5h o agendador pede ao worker que confira CAGED, Cadastro CNPJ, RAIS e ISS; só baixa e carrega se houver edição nova.
Na gestão › Dados dá para ver o andamento e o registro de cada execução, ligar ou desligar cada fonte e usar "Atualizar agora".
Arquivos baixados ficam em `var/fontes` (a edição do CNPJ pede ~30 GB livres; sem espaço, a execução termina em erro e avisa). Depois de carregar com sucesso, os do CNPJ e da RAIS são **apagados** e as tabelas de trabalho do CNPJ (estabelecimentos, empresas, Simples) são esvaziadas; se der erro, nada é apagado e o download retoma. O CAGED fica (a carga relê 21 meses, ~1 GB). Uma execução por vez.
Estado: `systemctl status investpoa-celery investpoa-celerybeat` · `journalctl -u investpoa-celery -f`.
O `deploy.sh` instala o Redis e as unidades se faltarem (`--sem-celery` pula).

## Ligar à chave `vps-deploy`
Uma entrada `investpoa` no despachante do servidor (`/usr/local/sbin/deploy-despachante`):
`[investpoa]=/home/investpoa/investpoa/deploy/deploy.sh` e o alvo na lista `ORDEM`. O despachante é reinstalado no servidor como root
(`install -m 755 -o root -g root .../despachante.sh /usr/local/sbin/deploy-despachante`).

## Operação
`journalctl -u investpoa-gunicorn -f` · `systemctl status investpoa-gunicorn` · log de deploys `var/logs/deploy.log`.
Desfazer tudo: `systemctl disable --now investpoa-gunicorn; rm /etc/systemd/system/investpoa-gunicorn.service /etc/nginx/sites-*/investpoa; systemctl reload nginx; sudo -u postgres dropdb investpoa_db; sudo -u postgres dropuser investpoa; deluser --remove-home investpoa`.
