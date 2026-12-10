import tempfile
from pathlib import Path

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import carga
from . import models as m

gestor = lambda f: login_required(user_passes_test(lambda u: u.is_active and u.is_staff, login_url=None)(f))

ARQUIVOS = [('dados', 'dados.js', 'Mapa e bordas dos bairros'), ('territorial', 'territorial.js', 'Panorama das empresas'),
            ('emprego', 'emprego.js', 'Emprego e renda'), ('setores', 'setores.js', 'Setores; opcional'),
            ('potencial', 'potencial.js', 'Retrato dos bairros; opcional')]
OPCIONAIS = {'setores', 'potencial'}


@gestor
def painel(request):
    contagens = [
        ('Bairros', m.Bairro.objects.count()), ('Atividades (CNAE)', m.Atividade.objects.count()),
        ('Empresas por bairro e atividade', m.EmpresasBairroAtividade.objects.count()),
        ('Série anual por bairro', m.SerieEmpresasAno.objects.count()),
        ('Emprego por bairro', m.EmpregoBairro.objects.count()), ('Meses do CAGED', m.MovimentoCaged.objects.count())]
    return render(request, 'gestao/painel.html', {
        'edicoes': m.EdicaoDados.objects.all(), 'contagens': contagens, 'arquivos': ARQUIVOS,
        'usuarios': get_user_model().objects.filter(is_staff=False).order_by('username')})


@gestor
@require_POST
def carregar(request):
    with tempfile.TemporaryDirectory() as pasta:
        for chave, nome, _ in ARQUIVOS:
            arq = request.FILES.get(chave)
            if arq is None and chave in OPCIONAIS:
                continue
            if arq is None:
                messages.error(request, f'Falta o arquivo {nome}. Envie dados.js, territorial.js e emprego.js.')
                return redirect('gestao_painel')
            (Path(pasta) / nome).write_bytes(arq.read())
        try:
            r = carga.carregar(pasta)
        except Exception as erro:  # arquivo fora do formato esperado: nada é gravado (carga é atômica)
            messages.error(request, f'Não foi possível carregar: {erro}')
            return redirect('gestao_painel')
    messages.success(request, f"Dados carregados: {r['mapa'][0]} bairros, {r['mapa'][1]} linhas bairro×atividade, "
                              f"{r['panorama'][1]} da série anual, {r['emprego']} bairros com emprego"
                              f"{', ' + str(r['setores']) + ' setores' if 'setores' in r else ''}"
                              f"{', retrato de ' + str(r['potencial']) + ' bairros' if 'potencial' in r else ''}.")
    return redirect('gestao_painel')


@gestor
@require_POST
def usuario_criar(request):
    """Conta de acesso às camadas 2 e 3 da Rê (não entra na gestão: is_staff fica falso)."""
    Usuario = get_user_model()
    nome = request.POST.get('username', '').strip()
    senha = request.POST.get('password', '')
    if not nome or Usuario.objects.filter(username__iexact=nome).exists():
        messages.error(request, 'Informe um usuário que ainda não exista.')
        return redirect('gestao_painel')
    try:
        validate_password(senha, Usuario(username=nome))
    except ValidationError as erro:
        messages.error(request, 'Senha recusada: ' + ' '.join(erro.messages))
        return redirect('gestao_painel')
    Usuario.objects.create_user(username=nome, password=senha)
    messages.success(request, f'Usuário {nome} criado.')
    return redirect('gestao_painel')


@gestor
@require_POST
def usuario_alternar(request, pk):
    usuario = get_object_or_404(get_user_model(), pk=pk, is_staff=False)
    usuario.is_active = not usuario.is_active
    usuario.save(update_fields=['is_active'])
    messages.success(request, f'{usuario.username}: {"ativo" if usuario.is_active else "desativado"}.')
    return redirect('gestao_painel')
