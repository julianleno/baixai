# Roadmap do Baixai

Atualizado em 26/12/2026, na versão 2.1.0.

## O que entrou na 2.1.0

### Arquivos que se perdiam

| Problema na 2.0 | Como ficou |
|---|---|
| `101.pdf` e `102.pdf` viravam os dois `.pdf`, e o segundo era pulado como "já baixado" | O nome do autor fica inteiro; nome repetido na mesma aula vira `nome (2).pdf` |
| "Curso Completo", "100 ideias" e "ÁS 16H" perdiam palavras e números no nome da pasta | Só sai o que o Windows não aceita. Pastas criadas pela 2.0 continuam reconhecidas |
| Anexo que falhava era ignorado e a aula aparecia como baixada | A aula fica como falha, com o motivo, e **Tentar falhas de novo** busca só o que falta |
| Aula só de material interrompida no meio contava como pronta | O arquivo `.incompleta` marca a aula até tudo terminar |
| Dois cursos do mesmo clube gravavam na mesma pasta | O segundo ganha o número do produto no nome |
| Google Drive: a página de login podia ser salva como PDF, e arquivo grande ia todo para a memória | Baixa pelo endereço atual do Drive, em pedaços, com o nome de verdade |
| Várias planilhas do Google na mesma aula: só a primeira baixava | Baixam todas |

### Download que parava ou travava

| Problema na 2.0 | Como ficou |
|---|---|
| Internet caía de madrugada e todas as aulas restantes viravam falha | O painel espera e continua sozinho |
| O computador suspendia ou reiniciava e o download parava | O Windows não suspende durante o download, e ele volta quando o painel abre |
| Login novo só chegava ao curso ativo; ao trocar de curso, "login vencido" | O login acompanha a troca, se for da mesma conta |
| Login renovado com o painel desligado nunca chegava ao painel | A extensão reenvia enquanto você usa a Hotmart |
| `curso.json` cortado por queda de luz impedia o painel de abrir | Gravação segura, e curso quebrado não derruba o painel |
| **Continuar** não fazia nada quando só restavam falhas | Tenta as falhas de novo |
| Pausar dava erro em macOS e Linux | Funciona nos dois |

### Painel e extensão

- **Fila de cursos**, pela vitrine, pela tela do curso ou enviando pela extensão durante um download.
- A atualização a cada 2 segundos não engole mais cliques nem tira o foco do teclado; os módulos abrem com Enter.
- **Captura desligada** agora desliga de verdade: antes, o login continuava sendo guardado e enviado.
- O modo antigo de coleta não põe mais o vídeo de uma aula em outra.
- A extensão pede menos permissões: saíram `cookies`, `scripting` e `clipboardWrite`, que não eram usadas.

## Dependências

| Item | Antes | Agora | Por quê |
|---|---|---|---|
| Python | 3.10+ | **3.11+** | O 3.10 saiu de suporte, e o [yt-dlp 2026.10.26](https://github.com/yt-dlp/yt-dlp/releases/tag/2026.10.26) deixou de aceitá-lo |
| yt-dlp | sem mínimo | **2026.12.12** ou mais novo | Sem mínimo, instalações antigas ficavam em versões com [falhas de segurança já corrigidas](https://github.com/yt-dlp/yt-dlp/security/advisories) |
| requests | 2.34.2 | 2.34.2 | Já é a última |
| beautifulsoup4 | 4.15.0 | 4.15.0 | Já é a última |
| pytest | 9.1.1 | 9.2.0 | Só para desenvolvimento |

## APIs de que o app depende

Nenhuma é documentada pela Hotmart: podem mudar sem aviso. Em 26/12/2026, sem login, as quatro rotas responderam 401 ou 403 (existem), e rotas inventadas responderam 404.

| Uso | Rota | Situação |
|---|---|---|
| Grade do curso | `consumption-gateway-ga /v1/navigation` | Existe |
| Descrição e vídeo da aula | `consumption-gateway-ga /v2/web/lessons/{hash}` | Existe |
| Lista de anexos | `consumption-gateway-ga /v1/pages/{hash}/complementary-content` | Existe. Os anexos vieram para cá em novembro, e [outros projetos quebraram](https://github.com/OpenSelena/omniget/issues/157); o Baixai já usa a rota nova |
| Link do anexo | `hot-club-api /rest/v3/attachment/{id}/download` | Existe |
| Google Drive | `drive.usercontent.google.com/download` | Testada com arquivos públicos |
| Extensão → painel | `127.0.0.1:8765` | Chromium 159 não bloqueou, apesar da [proteção nova de rede local](https://developer.chrome.com/blog/local-network-access) |

**Falta provar:** um curso real com login válido. O que foi testado de ponta a ponta usou uma Hotmart simulada, com yt-dlp, FFmpeg e navegador de verdade.

## Próximos passos

### 1. Antes de divulgar a 2.1.0

1. Baixar uma aula real, com vídeo e anexo, usando login novo.
2. Publicar a release `v2.1.0`. O repositório ainda não tem nenhuma, então ninguém sabe que versão usa.
3. Ligar as Issues no GitHub. Estão desligadas, e quem encontra um erro não tem onde avisar.
4. Escolher a licença. Não há nenhuma aqui nem no projeto original; como o Baixai é um fork, é preciso combinar com o autor, [markssants](https://github.com/markssants/Baixador-de-Curso-Hotmart).

### 2. Proteção contra quebras

1. Testes automáticos no GitHub (Windows e Linux) a cada mudança, e uma vez por semana com o yt-dlp mais novo.
2. Aceitar comandos só da extensão do Baixai. Hoje, qualquer extensão instalada no navegador consegue falar com o painel.
3. Avisar no painel quando sair versão nova.

### 3. Funções novas

1. Legendas em `.srt` junto do vídeo. Depende de ver, num curso real, como a Hotmart as entrega.
2. Escolha de qualidade (720p, 1080p, máxima), para quem tem pouco espaço.
3. Escolher módulos antes de baixar. Hoje só dá pela coleta antiga.
4. Nome bonito do curso no lugar do endereço (`formacao-x`).

### 4. Limpeza

1. Aposentar a coleta pela página (`content.js`, `inject.js` e parte do popup, mais de 1.200 linhas) quando o envio em 1 clique passar alguns meses sem precisar dela.
2. Fazer o modo terminal usar o motor do painel. Hoje ele tem um caminho próprio com o FFmpeg e baixa só o primeiro vídeo de cada aula.
3. Guardar as fontes junto do app. Hoje o painel as busca no Google a cada abertura.
