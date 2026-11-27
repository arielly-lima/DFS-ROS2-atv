# Ponderada — Navegação e mapeamento do labirinto

**Parte 1: navegação autônoma e mapeamento incremental com DFS e ROS 2.**

Autoria da implementação: **Arielly**.

O robô explora o labirinto com busca em profundidade (DFS), constrói um mapa
pelas oito células observadas ao redor e registra o percurso até alcançar
o alvo. O navegador não lê os mapas CSV, não chama `/get_map` e não usa
a posição do alvo retornada pelo serviço para escolher caminhos.

**Cobertura:** a exploração termina ao alcançar o alvo, pois o simulador
bloqueia movimentos após a vitória. O mapa produzido pode ser parcial.
DFS também não garante o menor caminho.

## 1. Instalação e compilação

Ambiente validado: **Ubuntu 24.04 no WSL 2, Python 3.12 e ROS 2 Jazzy**,
com suporte à janela Pygame pelo WSLg.

Clone este repositório e execute os comandos na sua pasta raiz, pelo terminal
Ubuntu. Para instalar ROS 2, colcon, Pygame e as ferramentas necessárias:

```bash
sudo bash scripts/instalar_ros.sh
bash scripts/compilar.sh
```

O instalador configura o repositório oficial do ROS 2 e foi preparado para
Ubuntu 24.04. Ele pressupõe que Ubuntu, WSL e WSLg já estejam disponíveis.

O código permanece neste repositório. Os diretórios `build`, `install` e `log`
ficam em `~/ponderada-s7-ws`, dentro do Linux, evitando o erro observado na
geração de interfaces em caminhos de build com espaços e acentos.
Após editar o código, compile novamente para atualizar a instalação.

## 2. Executar a navegação autônoma

Abra **dois terminais Ubuntu**, ambos na raiz do repositório.

No primeiro, carregue os ambientes e inicie o labirinto:

```bash
source /opt/ros/jazzy/setup.bash
source ~/ponderada-s7-ws/install/setup.bash
export ROS_DOMAIN_ID=0
ros2 run cg maze -- --map 1.csv
```

No segundo, carregue os mesmos ambientes e inicie a DFS:

```bash
source /opt/ros/jazzy/setup.bash
source ~/ponderada-s7-ws/install/setup.bash
export ROS_DOMAIN_ID=0
ros2 run cg_explorer dfs
```

O robô se movimenta sozinho e informa o progresso a cada 50 movimentos.
Ao alcançar o alvo, o navegador salva o resultado e encerra; a janela do jogo
continua aberta até ser fechada. `Ctrl+C` no navegador interrompe a exploração
e tenta salvar o estado já confirmado.

Para observar movimentos mais devagar:

```bash
ros2 run cg_explorer dfs --ros-args -p intervalo:=0.15
```

| Parâmetro | Padrão | Finalidade |
| --- | --- | --- |
| `intervalo` | `0.05` | Espera mínima em segundos após cada movimento confirmado |
| `timeout` | `10.0` | Limite de espera por serviço, resposta ou sensores |
| `saida` | `outputs/dfs` | Pasta-base para os resultados |

Use valores decimais para `intervalo` e `timeout`. Para repetir uma tentativa,
encerre o navegador, reinicie o jogo e só então execute uma nova DFS.
Durante a exploração, o navegador precisa de controle exclusivo do robô:
não use movimentos manuais nem reset simultaneamente.

## 3. Mapeamento, grafo e DFS

O mapa é um dicionário de posições `(linha, coluna)` para tipos de célula:
`b` significa parede, `f` significa livre e `t` significa alvo. Posições ausentes
são desconhecidas. As oito leituras são convertidas para esse referencial,
sem pressupor o tamanho do labirinto.

Cada célula transitável é um vértice do grafo. Vizinhos transitáveis nas quatro
direções cardinais têm uma aresta entre eles. Esse grafo é implícito na grade;
as diagonais ajudam a mapear, mas não permitem movimentos diagonais.

A DFS mantém o **mapa descoberto**, um conjunto de **visitados** e uma
**pilha** com o ramo atual da busca. Observar uma passagem não significa
visitá-la. A preferência é **cima → direita → baixo → esquerda**:

1. Observar a posição atual e atualizar o mapa.
2. Escolher um vizinho transitável ainda não visitado e pedir um movimento.
3. Após confirmação, atualizar a posição, marcar a célula como visitada
   e colocá-la na pilha.
4. Sem alternativas, voltar ao pai e remover o topo da pilha após confirmar
   o retorno. Na origem sem alternativas, encerrar com região esgotada.
5. Repetir até alcançar o alvo ou encontrar uma condição de interrupção.

A pilha é explícita, sem recursão. O histórico guarda todo o percurso,
incluindo retornos; a pilha conserva apenas o ramo atual. Na análise da busca,
o custo é O(V + E), sem incluir comunicação e renderização.

## 4. Posição, referencial e odometria

A posição estimada começa em `(0, 0)`. As coordenadas são relativas ao início
e podem ser negativas. Cada movimento confirmado atualiza essa estimativa:

| Comando | Deslocamento `(linha, coluna)` |
| --- | --- |
| `up` | `(-1, 0)` |
| `right` | `(0, 1)` |
| `down` | `(1, 0)` |
| `left` | `(0, -1)` |

Esse é um modelo de odometria discreta ideal, sem ruído ou derrapagem.
O simulador não representa rotação, portanto não há ângulo variável a estimar.
A primeira resposta de movimento calibra a origem absoluta do referencial;
as seguintes conferem a estimativa contra `robot_pos`, retornado pelo jogo.

O nó `navegador_dfs` assina `/culling_games/robot_sensors` com QoS
`best_effort` e chama `/move_command` assincronamente, com um comando pendente
por vez. Depois da confirmação, aceita somente sensores publicados após ela,
usando o metadado DDS `source_timestamp`.

**Condições de uso:** jogo e navegador no mesmo host/WSL, com relógio de sistema,
sem `use_sim_time`. A sincronização não foi validada entre computadores com
relógios diferentes. Rejeição de movimento, posição divergente, observação
contraditória ou timeout interrompem a navegação e tentam salvar o motivo.
O processo retorna zero ao alcançar o alvo e código diferente de zero nos
demais resultados.

## 5. Arquivos produzidos

Cada execução cria uma subpasta em `outputs/dfs` contendo:

- `relatorio.json`: resultado, duração, posições, comandos, histórico,
  visitados, pilha e células conhecidas.
- `mapa.txt`: visualização do mapa descoberto, com legenda e coordenadas.

No desenho, `#` é parede, `.` é livre, `?` é desconhecido, `T` é alvo,
`R` é robô e `*` é robô sobre o alvo. A área desenhada é o retângulo das
células conhecidas, sem presumir os limites completos do labirinto.
Em caso de timeout, o relatório identifica um eventual comando pendente
e conserva a última posição confirmada.

Evidências selecionadas da execução:

- [Mapa descoberto no 1.csv](docs/resultados/dfs-1/mapa.txt).
- [Relatório completo do 1.csv](docs/resultados/dfs-1/relatorio.json).
- [Resumo dos 11 mapas pelo ROS 2](docs/resultados/validacao-ros2.json).
- [Resumo da execução com janela real](docs/resultados/validacao-janela.json).

Execuções brutas são ignoradas pelo Git; `docs/resultados` contém a seleção
preservada para a entrega. Os caminhos `outputs/...` nos resumos identificam
os arquivos brutos da sessão original e podem ser reproduzidos pelo validador.

## 6. Validação e resultados

A partir da raiz do repositório, sem precisar carregar ROS:

```bash
python3 -m pytest src/cg_explorer/test -q
python3 scripts/verificar_mapas.py
```

**31 testes de lógica passaram**, incluindo becos, ciclos, alvo inacessível,
robô isolado, corredor longo, falhas na ida e na volta, observações inválidas,
timestamps, posição e exportação. Os 11 mapas também passaram na inspeção
estrutural. O ambiente de teste usa o `Robot` original para produzir sensores
e mover, sem fornecer o mapa completo ao navegador.

Com os ambientes ROS carregados, valide os processos reais de jogo e navegação:

```bash
python3 scripts/validar_dfs_ros.py
```

O script usa o domínio ROS 74 e tela virtual do SDL. O avaliador lê os CSVs
para conferir posições e cada célula salva, sem repassar esse conteúdo ao
navegador. Também verifica timeout sem simulador. Não execute duas validações
simultaneamente nesse domínio.

**Resultado: 11 de 11 mapas chegaram ao alvo, com o mapa conhecido conferido.**

| Mapa | Movimentos totais | Retornos | Células visitadas | Células conhecidas |
| --- | ---: | ---: | ---: | ---: |
| 1.csv | 124 | 10 | 115 | 292 |
| 2.csv | 142 | 20 | 123 | 299 |
| 3.csv | 398 | 103 | 296 | 669 |
| 4.csv | 144 | 14 | 131 | 339 |
| 5.csv | 324 | 59 | 266 | 614 |
| 6.csv | 612 | 251 | 362 | 800 |
| 7.csv | 640 | 271 | 370 | 812 |
| 8.csv | 496 | 165 | 332 | 749 |
| 9.csv | 422 | 116 | 307 | 698 |
| 10.csv | 730 | 339 | 392 | 841 |
| test.csv | 379 | 0 | 380 | 493 |

Retornos já estão incluídos nos movimentos totais. Células conhecidas incluem
paredes e passagens; visitadas contam posições ocupadas, incluindo o início.
As contagens coincidiram com os testes locais da DFS.

No `test.csv`, a BFS de diagnóstico encontrou um menor caminho de 25 passos,
enquanto a DFS percorreu 379 movimentos. A BFS é usada apenas na inspeção
dos arquivos; a navegação entregue usa DFS.

Para repetir a validação com janela real, que também passou no mapa 1.csv:

```bash
python3 scripts/validar_dfs_ros.py --mapas 1.csv --gui --intervalo 0.03
```

## 7. Estrutura e origem do projeto

```text
src/cg/                 Simulador original
src/cg_interfaces/      Mensagens e serviços originais
src/cg_teleop/          Controle manual original
src/cg_explorer/        Mapa, DFS, integração ROS, relatórios e testes
scripts/               Instalação, compilação e validações
docs/resultados/       Evidências selecionadas
```

O simulador foi fornecido por
[rmnicola/culling_games](https://github.com/rmnicola/culling_games).
Documentação da base: [README original do simulador](https://github.com/rmnicola/culling_games/blob/main/README.md).

Além do novo pacote, foram declaradas as dependências `ament_python` e
`python3-pygame` em `cg/package.xml`. Em `Game.run`, o desenho foi limitado
a 60 quadros por segundo para liberar processamento para a thread ROS.
As regras de grade, movimento, sensores e vitória foram preservadas.

Licença: [MIT](LICENSE).
