"""Carrega os agregados de ISS baixados por `baixar_fontes iss`."""
from datetime import date

from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from observatorio import models as m
from observatorio.extracao import iss


class Command(BaseCommand):
    help = __doc__

    def handle(self, *args, **options):
        try:
            dados = iss.ler()
            referencia = dados['competencia']
            gerada_em = date.fromisoformat(dados['gerada_em'])
            versao = dados['versao']
        except FileNotFoundError as erro:
            raise CommandError('Nenhum arquivo de ISS; rode baixar_fontes iss.') from erro
        except (KeyError, TypeError, ValueError) as erro:
            raise CommandError('Arquivo de ISS inválido; baixe a fonte novamente.') from erro

        campos = {
            'referencia': referencia,
            'gerada_em': gerada_em,
            'descricao': 'Arrecadação de ISS por período, subitem, bairro e tipo de recolhimento',
        }
        with transaction.atomic():
            edicao, criada = m.EdicaoDados.objects.select_for_update().get_or_create(fonte='iss', defaults=campos)
            atual = m.ResumoCidade.objects.filter(chave='iss').first()
            if atual and not criada:
                versao_atual = atual.dados['versao']
                tem_mapa_novo = dados.get('por_bairro_item') and not atual.dados.get('por_bairro_item')
                if (versao == versao_atual and not tem_mapa_novo) or versao[1] < versao_atual[1]:
                    self.stdout.write(f'ISS já carregado até {edicao.referencia}.')
                    return

            m.ResumoCidade.objects.update_or_create(chave='iss', defaults={'dados': dados})
            if not criada:
                for campo, valor in campos.items():
                    setattr(edicao, campo, valor)
                edicao.save(update_fields=[*campos, 'carregada_em'])
            transaction.on_commit(cache.clear)

        self.stdout.write(self.style.SUCCESS(
            f'ISS carregado até {referencia}: {len(dados["mensal"])} meses e '
            f'{len(dados["mensal_por_subitem"])} registros por mês e subitem.'
        ))
