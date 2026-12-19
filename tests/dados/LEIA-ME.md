# Frases novas para medir o classificador

`frases_novas.csv` guarda descrições de corretiva escritas **por uma pessoa, sem olhar o dicionário**
do classificador (`src/classificador.py`), com a resposta certa de cada uma. É a única medida do
classificador em texto que ele não viu: o acerto contra o gabarito do gerador é 100% porque o gabarito
usa as mesmas listas de palavras do dicionário.

Como preencher (uma linha por frase, separador `;`, salvar em UTF-8):

| descricao | componente | problema | acao |
|---|---|---|---|
| texto como o técnico escreveria | o que quebrou | o que aconteceu | o que foi feito |

Deixe em branco o que o texto não diz (por exemplo, uma frase sem componente).

Regras para o número valer:
1. Escreva as frases **antes** de olhar o dicionário e não as use para ampliá-lo antes da primeira medida.
2. Rode `python -m src.classificador` (ou o teste) e **anote o acerto da primeira vez**.
3. Se depois você ampliar o dicionário com estas frases, o novo acerto deixa de ser teste: é ajuste.

O arquivo está vazio (só o cabeçalho): ainda não há medida do classificador em texto novo.
