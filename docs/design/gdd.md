# GDD — 2D Game Split Platform (nome provisório)

Documento de design vivo: descreve o que o jogo **é agora** e o que já foi decidido. Planos e ideias
soltas vão em "Perguntas em aberto" até virarem decisão. Decisões técnicas ficam em `docs/decisions/`.

## Visão geral
- **Gênero:** plataforma 2D, pixel art.
- **Pitch (1 frase):** _a definir_
- **Plataformas alvo:** _a definir_ (PC/Windows por padrão)
- **Engine:** Godot 4.7.2, GDScript, renderer GL Compatibility.

## O "split"
O nome do projeto fala em "split", mas o conceito ainda não foi definido. Possibilidades a decidir:
- tela dividida (split-screen) para 2 jogadores?
- personagem que se divide em dois?
- mundo/fase dividida em duas camadas ou dimensões?
- outra coisa?

Até isso ser decidido, nenhuma mecânica de "split" deve ser implementada.

## Pilares
_3 frases curtas que guiam toda decisão (ex.: "controle preciso", "fases curtas", "...")._ A definir.

## Loop principal
_O que o jogador faz a cada poucos segundos, a cada fase e ao longo do jogo._ A definir.

## Controles (implementado)
| Ação | Teclado | Gamepad |
|---|---|---|
| Andar | A / D ou ← / → | analógico esquerdo, D-pad |
| Cima / baixo | W / S ou ↑ / ↓ | analógico esquerdo, D-pad |
| Pular | Espaço ou Z | botão A (Xbox) / X (PlayStation) |

`move_up` e `move_down` existem no mapa de entrada mas ainda não fazem nada.

## Movimento do jogador (implementado)
- Corrida com aceleração e desaceleração, controle no ar menor que no chão.
- Pulo com altura variável: soltar o botão no meio da subida corta o pulo.
- Queda mais rápida que a subida.
- Coyote time (ainda dá para pular logo depois de sair da borda) e jump buffer (apertar pulo um pouco
  antes de tocar o chão também vale).
- Números em `data/player_movement.tres` (script `data/player_movement.gd`). Valores iniciais: velocidade
  110 px/s, pulo de 40 px, 0,38 s até o topo, 0,28 s para cair, coyote 0,10 s, buffer 0,12 s.
  Ainda não foram testados em jogo; ajustar com `/tune` e registrar em `balance-log.md`.

## Câmera (implementado)
Câmera presa ao jogador com suavização leve. Sem limites por fase ainda.

## Fases
- `test_level`: caixa de areia para testar o movimento (chão com um buraco, plataforma baixa, plataforma
  atravessável por baixo, degrau). Cair no buraco faz o jogador voltar ao início.
- Fases reais: _a definir_.

## Arte
- Resolução base 320x180, escala inteira, filtro nearest (ver ADR de resolução).
- Personagem e cenário atuais são formas coloridas provisórias.
- **Tamanho do tile:** _a definir_ (16x16 é comum para 320x180).
- **Tamanho do personagem:** colisão atual de 10x14 px; arte _a definir_.
- **Paleta:** _a definir_.

## Áudio
_A definir._

## Primeira versão jogável (MVP)
_O mínimo que precisa existir para o jogo ser jogável do começo ao fim de uma fase._ A definir.

## Fora do escopo (por enquanto)
_A definir._

## Perguntas em aberto
- O que é o "split"?
- Pitch, pilares e loop principal.
- Tamanho do tile e do personagem, paleta.
- Inimigos, perigos, coletáveis?
- Escopo do MVP.
