<p align="center"><img src="assets/logo-256.png" width="112" alt="Baixai"></p>

<h1 align="center">Baixai</h1>

<p align="center">Baixa cursos da Hotmart Club com um painel no navegador: vitrine com todos os seus cursos, pausa, continua e acelera de madrugada.</p>

> **Projeto para fins educacionais.** Serve para estudar automação de navegador, streaming HLS e
> downloads paralelos. Use apenas em cursos que você comprou e tem acesso legítimo, e respeite os
> termos de uso da Hotmart e os direitos dos autores. Não redistribua o conteúdo baixado.

Baixa um curso da **Hotmart Club** para o seu computador: vídeos, descrições e materiais, organizados
em pastas por módulo e aula. Funciona em duas partes:

1. Uma **extensão de navegador** que cataloga o curso (módulos, aulas, vídeos, materiais).
2. O **painel do Baixai** no navegador (ou o script de terminal) que faz o download.

Fork de [markssants/Baixador-de-Curso-Hotmart](https://github.com/markssants/Baixador-de-Curso-Hotmart).

---

## ⚡ O que ele faz

- **Curso em 1 clique:** com uma aula aberta, a extensão manda o curso e o painel monta a grade inteira pela API da Hotmart em segundos.
- **Vitrine "Seus cursos":** o painel abre mostrando todos os cursos da pasta de download, com o progresso de cada um. Um curso baixa por vez.
- **Você escolhe o que baixar:** uma aula, um módulo ou o curso todo. Aulas escolhidas baixam na ordem dos cliques, e o download para nelas.
- **Fila de cursos:** ponha outros cursos na fila; cada um começa quando o anterior termina. Um curso enviado pela extensão durante um download entra na fila sozinho.
- **Feito para passar a noite:** se a internet cai, o painel espera e continua; se o computador reinicia, o download volta quando o painel abre; e o Windows não suspende enquanto há aula baixando (a tela apaga normalmente).
- **Painel com cara de desktop retrô:** janelas do Mac OS 9, visor LCD, terminal de Linux e 4 papéis de parede anos 2000 (Aqua, Y2K, PS2 e Colina). Rodar, Pausar e Continuar: você para hoje e continua amanhã do ponto onde parou, inclusive no meio de um vídeo.
- **Download em pedaços paralelos** (estilo IDM) com o [yt-dlp](https://github.com/yt-dlp/yt-dlp). Teste real: 13,8 MB/s com 8 pedaços contra 2,8 MB/s com 1; um vídeo de 1 hora em 11 segundos.
- **Modo Turbo e modo Leve:**

  | Modo | Aulas ao mesmo tempo | Pedaços por vídeo | Limite de banda | Prioridade no Windows |
  |---|---|---|---|---|
  | Turbo | 3 | 8 | sem limite | normal |
  | Leve | 1 | 2 | ~1 MB/s | abaixo do normal |

  O Turbo liga sozinho de madrugada (padrão: 0h às 7h, ajustável) e você liga ou desliga na hora pelo interruptor.
  Em **Ajustes** você muda quantas aulas o Turbo baixa ao mesmo tempo e o limite de banda do Leve.
- **Velocidade e tempo restante** enquanto baixa, e **aviso do Windows** quando termina ou quando o login vence.
- **Login renovado sozinho:** abrir qualquer aula da Hotmart com a extensão ligada manda o login novo ao painel, que continua o download.
- **Pasta de download à sua escolha**, levando junto o que já baixou.
- **Assistir ou abrir a pasta** de cada aula direto no painel.
- **Link novo para cada vídeo:** os links de vídeo da Hotmart vencem em ~8 minutos; o download pede um link recém-assinado antes de cada vídeo.
- **Descrições** em `descricao.txt` e **materiais** em `Materiais/`: anexos da Hotmart (planilhas, PDFs etc.), PDFs, Google Drive e Google Docs/Planilhas/Apresentações públicos (exportados como PDF/XLSX).
- **Pula o que já baixou:** a aula só conta como baixada com o vídeo inteiro e todos os anexos da Hotmart no disco; download interrompido continua de onde parou.

---

## 🛠️ Requisitos

- **Python 3.11+** (o yt-dlp deixou de aceitar o 3.10 em outubro de 2026)
- **FFmpeg** no PATH (`ffmpeg -version` deve funcionar)
  - Windows: `winget install Gyan.FFmpeg`
  - macOS: `brew install ffmpeg`
  - Linux: `sudo apt install ffmpeg`
- **Navegador Chromium** (Chrome, Edge, Brave, Vivaldi, Opera)

```bash
pip install -U -r requirements.txt
```

Rode o mesmo comando ao atualizar o Baixai: ele traz também o yt-dlp novo. Depois, recarregue a extensão na página de extensões do navegador.

---

## 🚀 Como usar

### 1. Instale a extensão

1. Abra a página de extensões do navegador (`chrome://extensions/`, `edge://extensions/`, `vivaldi://extensions/`…).
2. Ligue o **Modo do desenvolvedor**.
3. Clique em **Carregar sem compactação** e escolha a pasta `extensao_hotmart`.

### 2. Ligue o painel (uma vez só)

```bash
python painel.py --instalar
```

O painel passa a ligar escondido junto com o Windows, em `http://127.0.0.1:8765`. Parado, não gasta
nada perceptível. Se você o desativou nos aplicativos de inicialização do Windows, rodar o comando de novo reativa. Para desfazer: `python painel.py --desinstalar`. Para abrir só agora, sem instalar:
`python painel.py`.

> O `--instalar` usa a pasta Inicializar do Windows. Em macOS/Linux, rode `python painel.py` quando for usar.

### 3. Mande o curso para o painel

1. Abra qualquer aula do curso na Hotmart.
2. No popup da extensão, clique em **Enviar curso para o painel**. O painel monta a grade inteira em segundos.
3. Clique em **Abrir painel**.

> **Coleta pela página (modo antigo):** se a API da Hotmart mudar, o popup ainda tem, recolhido, o robô que passa
> aula por aula (**1. Escanear grade**, **2. Coletar vídeos**, **3. Enviar para o painel**). É mais lento.

### 4. Baixe pelo painel

- **Rodar / Continuar:** começa ou continua de onde parou.
- **Pausar:** para na hora; o vídeo em andamento continua do mesmo ponto quando você rodar de novo.
- **Interruptor Turbo:** liga ou desliga o modo Turbo. Com o horário automático ligado, a escolha manual vale até a próxima virada; sem ele, até você mudar.
- **Ligar Turbo sozinho das __h às __h:** horário automático do Turbo ("das 0h às 0h" = o dia todo).
- **Baixar só esta aula:** abra o curso, clique no módulo e depois na seta ao lado da aula. Com o curso todo baixando, a aula passa na frente; com outro curso baixando, ela entra na fila. No terminal do painel, `baixar` e um pedaço do nome fazem o mesmo.
- **Baixar só este módulo:** fica no topo do módulo aberto.
- **Baixar o curso todo:** aparece quando há aulas escolhidas, para voltar a baixar tudo em sequência.
- **Pôr na fila / Tirar da fila:** ao pedir outro curso com um baixando, você escolhe entre a fila e baixar agora. No terminal do painel, `fila` mostra a ordem.
- **Tentar falhas de novo:** aparece quando alguma aula falhou; o motivo fica ao lado da aula.
- **Ajustes:** aulas ao mesmo tempo no Turbo, limite de banda do Leve e a **pasta de download** (botão **Escolher pasta**; marque **Levar junto o que já baixou** para não baixar de novo).
- **Login válido até …:** o login vence depois de alguns dias. Quando vencer, o painel para e mostra um aviso do Windows. Abra qualquer aula da Hotmart com a extensão ligada: o login novo chega sozinho e o download continua.

---

## 💻 Modo terminal (alternativo)

No popup, em **Coleta pela página**, use **Salvar curso.json** e rode:

```bash
python hotmark.py "caminho/para/curso.json"
```

Baixa um vídeo por vez com o FFmpeg, mostrando o progresso no terminal, e pula o que já existe. Quando a aula tem mais de um vídeo, o terminal baixa só o primeiro; o painel baixa todos.

---

## 📂 Pastas geradas

```text
Cursos/
└── Nome_do_Curso/
    ├── curso.json                 ← curso enviado ao painel (contém seu login: não compartilhe)
    ├── log.txt
    ├── 01_Primeiro Modulo/
    │   ├── 01_Boas Vindas/
    │   │   ├── Boas Vindas.mp4
    │   │   ├── Boas Vindas (2).mp4    ← 2º vídeo, quando a aula tem mais de um
    │   │   ├── descricao.txt
    │   │   └── Materiais/
    │   │       └── apostila.pdf
    │   └── 02_Segunda Aula/
    └── 02_Segundo Modulo/
```

Títulos com mais de 60 caracteres são cortados no nome da pasta e do vídeo, para o caminho caber no limite de 260 caracteres do Windows.

---

## 🗺️ Próximos passos

O que mudou em cada versão e o que vem depois está em [docs/ROADMAP.md](docs/ROADMAP.md).

---

## 🧪 Testes

```bash
python -m pytest tests -q
```

---

## ❓ Problemas comuns

**O painel avisa que o login venceu.** Abra qualquer aula da Hotmart com a extensão ligada; o login novo vai sozinho para o painel e o download continua. O que já baixou continua salvo.

**Aula falhou com "não consegui pedir o link do vídeo".** A internet está de pé, mas a Hotmart não entregou o link desta aula. Clique em **Tentar falhas de novo**; se continuar, abra a aula na Hotmart e veja se ela toca.

**Aula falhou com "material não baixou".** O vídeo pode já estar na pasta; falta um anexo da Hotmart. **Tentar falhas de novo** busca só o que falta. Links externos mortos na descrição não contam como falha: ficam no `log.txt`.

**O painel mostra 0 cursos depois de usar o modo terminal.** O painel só abre cursos que recebeu. Envie o curso pela extensão (**Enviar ao painel**): ele usa a mesma pasta e pula o que o terminal já baixou.

**Download pelo painel e pelo terminal ao mesmo tempo.** Use um só: os dois gravam nas mesmas pastas.

**"Painel desligado" na extensão.** Rode `python painel.py --instalar` (ou `python painel.py`).

**`ffmpeg` não reconhecido.** Instale o FFmpeg e confira com `ffmpeg -version`.

### Limitações conhecidas

- Pastas do Google Drive na descrição não são baixadas; arquivos privados do Google Docs são pulados.

---

## 🔒 Segurança

- O painel só escuta em `127.0.0.1` e só aceita comandos da própria página e da extensão; outros sites abertos no navegador não conseguem controlá-lo.
- `curso.json` contém o seu login, e o login da Hotmart traz dentro o seu nome, e-mail e endereço. Ele e o `painel_config.json` ficam fora do git (`.gitignore`). Nunca envie esses arquivos a ninguém, nem para pedir ajuda.
- Com a captura desligada no popup, a extensão não guarda nem envia o login.
