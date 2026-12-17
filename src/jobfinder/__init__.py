"""JobFinder: busca de emprego assistida, para várias pessoas.

Camadas:
- ``dominio``: regras puras (sem disco, sem rede);
- ``servicos``: casos de uso, recebem as dependências por parâmetro;
- ``infra``: arquivos, HTTP e conversões;
- ``cli``: linha de comando, monta as dependências e mostra as mensagens.

O número da versão fica só no ``pyproject.toml`` (lido por ``jobfinder.versao``).
"""
