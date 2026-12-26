"""Baixai — painel de download no navegador: http://127.0.0.1:8765

python painel.py               abre o painel (e o navegador)
python painel.py --instalar    liga o painel junto com o Windows, escondido
python painel.py --desinstalar desfaz o --instalar
"""
import json
import os
import subprocess
import sys
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from hotmark import loga
from painel_motor import AQUI, Motor

PORTA = 8765
LIMITE_CORPO = 20 * 1024 * 1024
ATALHO = 'Baixai.lnk'
ATALHO_ANTIGO = 'Hot Downloader.lnk'  # nome de antes do Baixai

PAGINA = r"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Baixai</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Cdefs%3E%3ClinearGradient id='g' x1='0' y1='0' x2='1' y2='1'%3E%3Cstop offset='0' stop-color='%23FFB347'/%3E%3Cstop offset='.55' stop-color='%23FF7A1A'/%3E%3Cstop offset='1' stop-color='%23C8461A'/%3E%3C/linearGradient%3E%3C/defs%3E%3Cpath d='M8 3h16a2 2 0 0 1 2 2v24l-10-6.5L6 29V5a2 2 0 0 1 2-2z' fill='url(%23g)' stroke='%233A1A08' stroke-width='1.2'/%3E%3Cpath d='M16 8.5v8.5m-4-4 4 4.2 4-4.2' fill='none' stroke='%23fff' stroke-width='2.6' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@500;600;700&family=IBM+Plex+Sans:wght@400;500;600&family=VT323&family=Doto:wght@700;900&display=swap">
<style>
/* Desktop anos 90/2000: janelas Platinum (Mac OS 9) com aba do BeOS no curso ativo, visor LCD estilo Winamp,
   terminal CRT de Linux e papéis de parede anos 2000. Claro = Platinum, escuro = Graphite. */
:root{
  --cromo:#DCDCDC; --cromo2:#EDEDED; --luz:#FFFFFF; --escuro:#8A8A8A; --linha:#1E1E1E;
  --texto:#111111; --apagado:#505050; --aba:#FFCB00; --aba-texto:#111111; --lcd:#0E1A10; --lcd-texto:#8CFF9E;
  --azul:#3366CC; --verde:#2E9E4E; --vermelho:#C8323C; --laranja:#FF7A1A;
  --ceu1:#1E6FD9; --ceu2:#7CC4FF; --ceu3:#DDF2FF; --sol:#FFFBE6; --morro1:#7ED957; --morro2:#2F9E44; --morro3:#1B6E3A;
  --vidro:#FFFFFF; --aurora1:#7CC4FF; --aurora2:#B8F2E6; --estrela:#FFFFFF; --estrelas:0;
  --titulo:"Chakra Petch","Segoe UI",system-ui,sans-serif;
  --texto-f:"IBM Plex Sans","Segoe UI",system-ui,sans-serif;
  --crt:"VT323",ui-monospace,Consolas,monospace;
  --digito:"Doto","VT323",ui-monospace,monospace;
}
@media (prefers-color-scheme:dark){:root{
  --cromo:#3B3E46; --cromo2:#474B55; --luz:#646873; --escuro:#1C1E23; --linha:#09090B;
  --texto:#EDEDED; --apagado:#A9ACB4; --aba:#E3B300; --lcd:#06100A; --lcd-texto:#7DF59A;
  --azul:#5B8CFF; --verde:#5FD385; --vermelho:#FF6B6B; --laranja:#FF9F43;
  --ceu1:#050A24; --ceu2:#102A63; --ceu3:#1D4E8C; --sol:#9FE8FF; --morro1:#1F5C66; --morro2:#123D48; --morro3:#0A2330;
  --vidro:#9FE8FF; --aurora1:#3DF2B5; --aurora2:#8A7CFF; --estrelas:1; color-scheme:dark}}

*{box-sizing:border-box}
body{margin:0;background:#0C1E4A;color:var(--texto);font:15px/1.5 var(--texto-f);min-height:100vh}
button,select,input{font:inherit;color:inherit}
:focus-visible{outline:2px dotted var(--laranja);outline-offset:2px}
[hidden]{display:none!important}

/* papéis de parede */
.fundo{position:fixed;inset:0;z-index:-1;pointer-events:none}
.fundo svg{width:100%;height:100%;display:none;position:absolute;inset:0}
body[data-papel="colina"] .fundo [data-p="colina"],body[data-papel="aqua"] .fundo [data-p="aqua"],
body[data-papel="y2k"] .fundo [data-p="y2k"],body[data-papel="ps2"] .fundo [data-p="ps2"]{display:block}
.bolha{animation:sobe 18s ease-in-out infinite alternate}
.bolha:nth-of-type(2n){animation-duration:24s}
@keyframes sobe{to{transform:translateY(-40px)}}
.particula{animation:flutua 9s ease-in-out infinite alternate}
.particula:nth-of-type(3n){animation-duration:13s}
@keyframes flutua{to{transform:translateY(-60px);opacity:.2}}
.brilho{animation:cintila 2.4s ease-in-out infinite alternate;transform-box:fill-box;transform-origin:center}
.brilho:nth-of-type(2n){animation-delay:1.1s}
@keyframes cintila{to{transform:scale(.5) rotate(45deg);opacity:.4}}

/* barra de menu */
.menu{position:sticky;top:0;z-index:5;border-bottom:1px solid var(--linha);background:linear-gradient(var(--cromo2),var(--cromo));
  display:flex;align-items:center;gap:4px 16px;flex-wrap:wrap;padding:4px 16px;font-size:14px}
.logo{display:flex;align-items:center;gap:8px;font:700 19px/1 var(--titulo);background:none;border:0;padding:0;cursor:pointer}
.logo svg{width:26px;height:26px;filter:drop-shadow(1px 1px 0 rgb(0 0 0/.35))}
.menu .item{background:none;border:0;padding:3px 8px;font-weight:500;cursor:pointer}
.menu .item:hover{background:var(--azul);color:#fff}
.direita{margin-left:auto;display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.papel{display:flex;align-items:center;gap:6px;color:var(--apagado)}
.papel select,.campo select{background:var(--cromo2);border:1px solid var(--linha);border-radius:4px;padding:1px 4px;color:var(--texto)}
.turbo{display:flex;align-items:center;gap:8px;border:1px solid var(--linha);border-radius:4px;padding:3px 10px 3px 6px;cursor:pointer;font-weight:600;
  background:var(--cromo);box-shadow:inset 1px 1px 0 var(--luz),inset -1px -1px 0 var(--escuro)}
.led{width:12px;height:12px;border-radius:50%;background:radial-gradient(circle at 35% 35%,var(--luz),var(--escuro));border:1px solid var(--linha)}
.turbo[aria-pressed="true"] .led{background:radial-gradient(circle at 35% 35%,#FFE3B0,var(--laranja) 60%);box-shadow:0 0 8px var(--laranja)}
.hora{font-variant-numeric:tabular-nums;color:var(--apagado)}
body.acendeu .turbo .led{animation:acende .9s ease-out}
@keyframes acende{40%{box-shadow:0 0 22px 6px var(--laranja)}}

.pagina{max-width:1100px;margin:0 auto;padding:30px 16px 80px}

/* janela Platinum com aba BeOS */
.janela{position:relative;margin-top:30px;min-width:0;display:flex;flex-direction:column;border:1px solid var(--linha);
  box-shadow:inset 1px 1px 0 var(--luz),inset -1px -1px 0 var(--escuro),3px 4px 0 rgb(0 0 0/.35);background:var(--cromo)}
.aba{position:absolute;bottom:100%;left:-1px;max-width:calc(100% + 2px);display:flex;align-items:center;gap:8px;padding:3px 12px 3px 8px;
  border:1px solid var(--linha);border-bottom:0;background:linear-gradient(var(--cromo2),var(--cromo));font:600 13px/1.4 var(--titulo);white-space:nowrap}
.aba span{overflow:hidden;text-overflow:ellipsis}
.ativa .aba{background:linear-gradient(#FFE36B,var(--aba));color:var(--aba-texto)}
.fechar{width:12px;height:12px;flex:none;border:1px solid var(--linha);background:var(--cromo2);box-shadow:inset 1px 1px 0 var(--luz)}
.ativa .fechar{background:#FFF3B8}
.barra{height:16px;margin:4px 4px 0;background:repeating-linear-gradient(var(--escuro) 0 1px,var(--luz) 1px 2px,transparent 2px 3px);opacity:.6}
.corpo{margin:6px;padding:16px;background:var(--cromo2);border:1px solid var(--escuro);display:flex;flex-direction:column;gap:12px;flex:1;min-width:0}

h1{font:700 clamp(28px,5vw,46px)/1.05 var(--titulo);margin:0;letter-spacing:-.01em;text-wrap:balance;overflow-wrap:anywhere}
h2{font:700 22px/1.15 var(--titulo);margin:0;overflow-wrap:anywhere}
.cabeca{display:flex;align-items:end;justify-content:space-between;gap:10px 24px;flex-wrap:wrap;color:#fff;
  text-shadow:0 1px 0 rgb(0 0 0/.5),0 2px 10px rgb(0 0 0/.45)}
.cabeca p{margin:0;max-width:52ch;font-size:14px}
.aviso{margin-bottom:14px;padding:12px 14px;border:1px solid var(--linha);background:var(--aba);color:#111;font-weight:500;
  box-shadow:inset 1px 1px 0 #FFF3B8,3px 4px 0 rgb(0 0 0/.35)}

.grade{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,320px),1fr));gap:12px 24px;margin-top:6px}

.progresso{height:16px;border:1px solid var(--linha);background:var(--cromo2);box-shadow:inset 1px 1px 0 var(--escuro);overflow:hidden}
.progresso i{display:block;height:100%;width:var(--p);background:linear-gradient(var(--luz) -60%,var(--azul) 55%,color-mix(in srgb,var(--azul) 70%,#000));
  border-right:1px solid var(--linha);transition:width .8s}
.progresso.anda i{background:repeating-linear-gradient(-45deg,var(--azul) 0 8px,color-mix(in srgb,var(--azul) 55%,var(--luz)) 8px 16px);
  background-size:22.6px 22.6px;animation:anda .8s linear infinite}
.progresso.ok i{background:linear-gradient(var(--luz) -60%,var(--verde) 55%,color-mix(in srgb,var(--verde) 70%,#000))}
@keyframes anda{to{background-position:22.6px 0}}
.mods{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;gap:2px}
.mods i{height:6px;background:linear-gradient(90deg,var(--azul) var(--p),var(--escuro) 0);opacity:.75}

.lcd{background:var(--lcd);color:var(--lcd-texto);border:1px solid var(--linha);box-shadow:inset 2px 2px 0 rgb(0 0 0/.6);padding:8px 12px;
  display:flex;align-items:baseline;gap:6px 12px;flex-wrap:wrap;text-shadow:0 0 6px color-mix(in srgb,var(--lcd-texto) 60%,transparent);min-width:0}
.lcd b{font:900 30px/1 var(--digito);letter-spacing:.04em;font-variant-numeric:tabular-nums}
.lcd span{font:20px/1 var(--crt)}
.lcd .apagado{opacity:.55}
.lcd.grande b{font-size:clamp(40px,8vw,64px)}
.letreiro{flex-basis:100%;overflow:hidden;white-space:nowrap;font:20px/1.2 var(--crt)}
.letreiro span{display:inline-block;padding-left:100%;animation:corre 16s linear infinite}
@keyframes corre{to{transform:translateX(-100%)}}

.estado{font-size:13.5px;display:flex;gap:8px;align-items:center;font-weight:500}
.estado:before{content:"";width:10px;height:10px;border-radius:50%;border:1px solid var(--linha);background:var(--escuro);flex:none}
.estado.vivo:before{background:var(--laranja);box-shadow:0 0 6px var(--laranja)}
.estado.ok:before{background:var(--verde)}

.botoes{display:flex;gap:10px;flex-wrap:wrap;margin-top:auto;align-items:center}
.btn{min-height:34px;padding:0 16px;border:1px solid var(--linha);border-radius:5px;font-weight:600;font-size:14px;cursor:pointer;
  background:linear-gradient(var(--cromo2),var(--cromo));box-shadow:inset 1px 1px 0 var(--luz),inset -1px -1px 0 var(--escuro)}
.btn:active{background:var(--escuro);color:var(--cromo2);box-shadow:inset 1px 1px 0 var(--linha)}
.btn:disabled{opacity:.45;cursor:default}
.padrao{border:2px solid var(--linha);border-radius:8px;padding:2px;display:inline-flex}
.confirma{border:1px solid var(--linha);background:var(--cromo);padding:10px 12px;font-size:13.5px;display:grid;gap:10px;
  box-shadow:inset 1px 1px 0 var(--luz),inset -1px -1px 0 var(--escuro)}
.confirma strong{display:flex;gap:8px;align-items:center}
.confirma strong:before{content:"!";display:grid;place-items:center;width:20px;height:20px;border-radius:50%;background:var(--aba);color:#111;border:1px solid var(--linha);font-weight:700;flex:none}
.leiame ol{margin:0;padding-left:22px;display:grid;gap:4px;font-size:14px}
.psiu{margin:4px 0 0;padding-top:10px;border-top:1px dashed var(--escuro);font-size:13.5px;color:var(--apagado)}
.psiu b{color:var(--texto)}
.psiu a{color:var(--azul);font-weight:600}
.menu a.item{color:inherit;text-decoration:none}
.menu .estrela{color:#B88A00;font-weight:600}
.segredos{margin:0;padding-left:18px;display:grid;gap:3px;font-size:13.5px}
.segredos code{font:16px/1 var(--crt);color:var(--texto)}

.campos{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:12px}
.campo{display:grid;gap:8px;align-content:start;font-size:14px;min-width:0;padding:12px;border:1px solid var(--escuro);box-shadow:inset 1px 1px 0 var(--luz)}
.campo b{font:700 15px/1.2 var(--titulo)}
.campo code{overflow-wrap:anywhere;color:var(--apagado);font-size:13px}
.campo label{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.campo input[type=checkbox]{accent-color:var(--laranja);width:16px;height:16px}

/* tela do curso */
.duas{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:0 24px;align-items:start}
.lista table{width:100%;border-collapse:collapse;font-size:14px;background:var(--cromo2)}
.lista th{text-align:left;font-weight:600;padding:4px 8px;background:linear-gradient(var(--cromo2),var(--cromo));border:1px solid var(--escuro);box-shadow:inset 1px 1px 0 var(--luz)}
.lista td{padding:4px 8px;white-space:nowrap;vertical-align:middle}
.lista td:first-child{white-space:normal;overflow-wrap:anywhere}
.lista tbody tr:nth-child(even) td{background:color-mix(in srgb,var(--cromo) 55%,var(--cromo2))}
.lista tr.mod td{font-weight:600;cursor:pointer}
.lista tr.mod:focus-visible{outline:2px solid var(--azul);outline-offset:-2px}
.lista tr.mod:hover td{background:color-mix(in srgb,var(--azul) 18%,var(--cromo2))}
.lista .num{text-align:right;font-variant-numeric:tabular-nums}
.lista .recuo{padding-left:26px}
.selo{display:inline-flex;align-items:center;gap:6px;font-size:13px}
.selo:before{content:"";width:9px;height:9px;border-radius:50%;border:1px solid var(--linha);background:var(--escuro);flex:none}
.selo.ok:before{background:var(--verde)} .selo.vai:before{background:var(--laranja)} .selo.erro:before{background:var(--vermelho)}
.selo.erro{color:var(--vermelho)}
.acao{width:28px;height:26px;border:1px solid var(--linha);border-radius:4px;background:linear-gradient(var(--cromo2),var(--cromo));
  box-shadow:inset 1px 1px 0 var(--luz);cursor:pointer;display:inline-grid;place-items:center;margin-left:4px;padding:0}
.acao svg{width:13px;height:13px}
.rolagem{overflow-x:auto;padding:0}
.filtro{display:flex;align-items:center;gap:6px;font-size:13.5px;padding:8px 10px 4px}
.filtro input{accent-color:var(--laranja)}

.crt{background:#050806;color:#9DFFB0;font:19px/1.2 var(--crt);min-height:260px;gap:2px;border-color:var(--linha);position:relative;
  text-shadow:0 0 5px rgb(120 255 150/.55)}
.crt:after{content:"";position:absolute;inset:0;pointer-events:none;background:repeating-linear-gradient(transparent 0 2px,rgb(0 0 0/.25) 2px 3px)}
.crt .linha{white-space:pre-wrap;overflow-wrap:anywhere}
.crt .prompt{color:#FFD166} .crt .cinza{color:#5FAF73} .crt .erro{color:#FF8A8A}
.cursor{display:inline-block;width:10px;height:17px;background:#9DFFB0;vertical-align:-2px;animation:pisca 1s steps(1) infinite}
@keyframes pisca{50%{opacity:0}}

/* terminal que aceita comandos */
.entrada{display:flex;gap:8px;align-items:center}
.entrada input{flex:1;min-width:0;background:transparent;border:0;outline:0;color:#9DFFB0;font:inherit;text-shadow:inherit;caret-color:#9DFFB0;padding:0}
.crt canvas{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}

/* easter eggs */
.treme{animation:treme .45s}
@keyframes treme{20%,60%{transform:translateX(-7px)}40%,80%{transform:translateX(7px)}}
.toast{position:fixed;left:16px;bottom:16px;z-index:20;max-width:min(380px,calc(100vw - 32px));border:1px solid var(--linha);background:var(--cromo);
  box-shadow:inset 1px 1px 0 var(--luz),inset -1px -1px 0 var(--escuro),4px 5px 0 rgb(0 0 0/.4);padding:12px 14px;display:flex;gap:12px;align-items:center;
  animation:entra .35s cubic-bezier(.3,1.4,.5,1)}
.toast b{display:block;font:700 15px/1.2 var(--titulo)}
.toast small{color:var(--apagado)}
.trofeu{flex:none;width:40px;height:40px;display:grid;place-items:center;border-radius:50%;background:radial-gradient(circle at 35% 30%,#FFF3B8,var(--aba) 60%,#B88A00);
  border:1px solid var(--linha);font:900 20px/1 var(--digito);color:#111}
@keyframes entra{from{transform:translateY(30px);opacity:0}}
.mascote{position:fixed;right:18px;bottom:18px;z-index:20;display:flex;align-items:flex-end;gap:10px;cursor:pointer;animation:entra .4s cubic-bezier(.3,1.4,.5,1)}
.mascote svg{width:64px;height:72px;flex:none;animation:boia 2.4s ease-in-out infinite;filter:drop-shadow(2px 3px 0 rgb(0 0 0/.35))}
@keyframes boia{50%{transform:translateY(-6px)}}
.balao{max-width:240px;background:#FFFFE1;color:#111;border:1px solid #111;border-radius:10px;padding:10px 12px;font-size:14px;box-shadow:3px 3px 0 rgb(0 0 0/.3);position:relative}
.balao:after{content:"";position:absolute;right:-9px;bottom:16px;border:8px solid transparent;border-left-color:#111}
.disquete{position:fixed;top:-60px;z-index:19;width:34px;height:34px;pointer-events:none;animation:cai linear forwards}
@keyframes cai{to{transform:translateY(calc(100vh + 120px)) rotate(540deg)}}
body.arcade{font-family:var(--crt);font-size:18px}
body.arcade h1,body.arcade h2,body.arcade .btn,body.arcade .aba,body.arcade .logo{font-family:var(--crt)!important;letter-spacing:.04em}
body.arcade:after{content:"";position:fixed;inset:0;z-index:30;pointer-events:none;
  background:repeating-linear-gradient(transparent 0 2px,rgb(0 0 0/.18) 2px 3px),radial-gradient(ellipse at center,transparent 60%,rgb(0 0 0/.45));mix-blend-mode:multiply}
body.arcade .fundo{filter:saturate(1.6) hue-rotate(-25deg) contrast(1.15)}

@media (max-width:800px){.duas{grid-template-columns:minmax(0,1fr)}.direita{margin-left:0}}
@media (prefers-reduced-motion:reduce){:not(.egg,.egg *,.treme){animation:none!important;transition:none!important}}
</style>
</head>
<body data-papel="aqua">
<div class="fundo" aria-hidden="true">
  <svg data-p="aqua" viewBox="0 0 1600 1000" preserveAspectRatio="xMidYMid slice">
    <defs>
      <linearGradient id="aq-ceu" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#062A6B"/><stop offset=".5" stop-color="#1B62C9"/><stop offset="1" stop-color="#7FC1FF"/></linearGradient>
      <linearGradient id="aq-faixa" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".55"/><stop offset=".5" stop-color="#BFE3FF" stop-opacity=".15"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
      <filter id="aq-borra"><feGaussianBlur stdDeviation="6"/></filter>
    </defs>
    <rect width="1600" height="1000" fill="url(#aq-ceu)"/>
    <path d="M-100 700C250 420 700 380 1000 520S1500 760 1750 600V1100H-100Z" fill="url(#aq-faixa)"/>
    <path d="M-100 820C300 560 760 560 1080 680S1520 860 1750 760V1100H-100Z" fill="url(#aq-faixa)" opacity=".7"/>
    <path d="M-100 380C300 180 650 260 980 360S1450 420 1750 220" stroke="#fff" stroke-opacity=".5" stroke-width="3" fill="none" filter="url(#aq-borra)"/>
    <path d="M-100 420C320 230 680 300 1000 400S1460 460 1750 270" stroke="#fff" stroke-opacity=".8" stroke-width="1.5" fill="none"/>
    <path d="M-100 700C250 420 700 380 1000 520S1500 760 1750 600" stroke="#fff" stroke-opacity=".9" stroke-width="2" fill="none"/>
    <ellipse cx="1180" cy="520" rx="420" ry="60" fill="#fff" opacity=".18" filter="url(#aq-borra)" transform="rotate(-12 1180 520)"/>
  </svg>
  <svg data-p="y2k" viewBox="0 0 1600 1000" preserveAspectRatio="xMidYMid slice">
    <defs>
      <linearGradient id="y-ceu" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#4CC9F0"/><stop offset=".55" stop-color="#7B9CFF"/><stop offset="1" stop-color="#C77DFF"/></linearGradient>
      <pattern id="y-grade" width="64" height="64" patternUnits="userSpaceOnUse"><path d="M64 0H0V64" fill="none" stroke="#fff" stroke-opacity=".22"/></pattern>
      <radialGradient id="y-bala" cx=".35" cy=".3" r=".75"><stop offset="0" stop-color="#fff" stop-opacity=".95"/><stop offset=".2" stop-color="#fff" stop-opacity=".25"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
      <filter id="y-borra"><feGaussianBlur stdDeviation="40"/></filter>
    </defs>
    <rect width="1600" height="1000" fill="url(#y-ceu)"/>
    <circle cx="260" cy="760" r="260" fill="#FF9F1C" opacity=".75" filter="url(#y-borra)"/>
    <circle cx="1350" cy="220" r="240" fill="#F15BB5" opacity=".7" filter="url(#y-borra)"/>
    <circle cx="1200" cy="860" r="220" fill="#B5E61D" opacity=".6" filter="url(#y-borra)"/>
    <rect width="1600" height="1000" fill="url(#y-grade)"/>
    <circle cx="300" cy="300" r="120" fill="#00B4D8" opacity=".55"/><circle cx="300" cy="300" r="120" fill="url(#y-bala)"/>
    <circle cx="1320" cy="640" r="150" fill="#FF7A1A" opacity=".55"/><circle cx="1320" cy="640" r="150" fill="url(#y-bala)"/>
    <circle cx="760" cy="860" r="70" fill="#9B5DE5" opacity=".6"/><circle cx="760" cy="860" r="70" fill="url(#y-bala)"/>
    <circle cx="1500" cy="420" r="40" fill="#B5E61D" opacity=".7"/><circle cx="1500" cy="420" r="40" fill="url(#y-bala)"/>
    <g fill="#fff">
      <path class="brilho" d="M560 160l10 34 34 10-34 10-10 34-10-34-34-10 34-10z"/>
      <path class="brilho" d="M1080 120l7 24 24 7-24 7-7 24-7-24-24-7 24-7z"/>
      <path class="brilho" d="M180 520l6 20 20 6-20 6-6 20-6-20-20-6 20-6z"/>
      <path class="brilho" d="M1460 820l9 30 30 9-30 9-9 30-9-30-30-9 30-9z"/>
    </g>
  </svg>
  <svg data-p="ps2" viewBox="0 0 1600 1000" preserveAspectRatio="xMidYMid slice">
    <defs>
      <radialGradient id="p-ceu" cx=".5" cy=".35" r=".8"><stop offset="0" stop-color="#173A8C"/><stop offset=".55" stop-color="#081538"/><stop offset="1" stop-color="#01030C"/></radialGradient>
      <linearGradient id="p-torre" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7FB4FF" stop-opacity="0"/><stop offset=".5" stop-color="#7FB4FF" stop-opacity=".35"/><stop offset="1" stop-color="#CFE3FF" stop-opacity=".75"/></linearGradient>
      <linearGradient id="p-chao" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5E8CFF" stop-opacity=".35"/><stop offset="1" stop-color="#000" stop-opacity="0"/></linearGradient>
    </defs>
    <rect width="1600" height="1000" fill="url(#p-ceu)"/>
    <g fill="url(#p-torre)">
      <rect x="180" y="420" width="46" height="400"/><rect x="250" y="520" width="30" height="300"/><rect x="320" y="300" width="60" height="520"/>
      <rect x="470" y="560" width="26" height="260"/><rect x="1080" y="380" width="54" height="440"/><rect x="1170" y="500" width="34" height="320"/>
      <rect x="1250" y="260" width="70" height="560"/><rect x="1380" y="470" width="40" height="350"/><rect x="1460" y="600" width="24" height="220"/>
      <rect x="700" y="640" width="20" height="180"/><rect x="860" y="600" width="28" height="220"/>
    </g>
    <rect y="820" width="1600" height="180" fill="url(#p-chao)"/>
    <path d="M0 820H1600" stroke="#9CC2FF" stroke-opacity=".6"/>
    <g fill="#CFE3FF">
      <circle class="particula" cx="220" cy="380" r="3"/><circle class="particula" cx="420" cy="260" r="2"/><circle class="particula" cx="610" cy="520" r="2.5"/>
      <circle class="particula" cx="800" cy="300" r="2"/><circle class="particula" cx="980" cy="460" r="3"/><circle class="particula" cx="1150" cy="240" r="2"/>
      <circle class="particula" cx="1300" cy="200" r="2.5"/><circle class="particula" cx="1450" cy="380" r="2"/><circle class="particula" cx="700" cy="160" r="1.8"/>
      <circle class="particula" cx="300" cy="160" r="2"/><circle class="particula" cx="1520" cy="560" r="2.5"/><circle class="particula" cx="900" cy="700" r="2"/>
    </g>
  </svg>
  <svg data-p="colina" viewBox="0 0 1600 1000" preserveAspectRatio="xMidYMid slice">
    <defs>
      <linearGradient id="c-ceu" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="var(--ceu1)"/><stop offset=".55" stop-color="var(--ceu2)"/><stop offset="1" stop-color="var(--ceu3)"/></linearGradient>
      <radialGradient id="c-sol" cx=".78" cy=".2" r=".45"><stop offset="0" stop-color="var(--sol)" stop-opacity=".95"/><stop offset=".25" stop-color="var(--sol)" stop-opacity=".35"/><stop offset="1" stop-color="var(--sol)" stop-opacity="0"/></radialGradient>
      <linearGradient id="c-m1" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="var(--morro1)"/><stop offset="1" stop-color="var(--morro2)"/></linearGradient>
      <linearGradient id="c-m2" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="var(--morro2)"/><stop offset="1" stop-color="var(--morro3)"/></linearGradient>
      <linearGradient id="c-vidro" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="var(--vidro)" stop-opacity="0"/><stop offset=".5" stop-color="var(--vidro)" stop-opacity=".55"/><stop offset="1" stop-color="var(--vidro)" stop-opacity="0"/></linearGradient>
      <linearGradient id="c-aurora" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="var(--aurora1)" stop-opacity="0"/><stop offset=".4" stop-color="var(--aurora1)" stop-opacity=".55"/><stop offset=".75" stop-color="var(--aurora2)" stop-opacity=".45"/><stop offset="1" stop-color="var(--aurora2)" stop-opacity="0"/></linearGradient>
      <radialGradient id="c-bolha" cx=".35" cy=".3" r=".7"><stop offset="0" stop-color="#fff" stop-opacity=".9"/><stop offset=".25" stop-color="#fff" stop-opacity=".15"/><stop offset=".85" stop-color="var(--vidro)" stop-opacity=".12"/><stop offset="1" stop-color="#fff" stop-opacity=".6"/></radialGradient>
      <filter id="c-borra"><feGaussianBlur stdDeviation="18"/></filter>
    </defs>
    <rect width="1600" height="1000" fill="url(#c-ceu)"/>
    <g style="opacity:var(--estrelas)" fill="var(--estrela)">
      <circle cx="120" cy="80" r="1.6"/><circle cx="300" cy="190" r="1.2"/><circle cx="520" cy="60" r="1.8"/><circle cx="700" cy="150" r="1.1"/>
      <circle cx="880" cy="40" r="1.5"/><circle cx="1050" cy="210" r="1.2"/><circle cx="1230" cy="90" r="1.7"/><circle cx="1420" cy="170" r="1.3"/>
    </g>
    <rect width="1600" height="1000" fill="url(#c-sol)"/>
    <path d="M-100 330C300 170 620 420 1000 250S1500 160 1750 260" stroke="url(#c-aurora)" stroke-width="120" fill="none" filter="url(#c-borra)" style="opacity:calc(.25 + .75 * var(--estrelas))"/>
    <path d="M-100 520C260 380 700 640 1100 470S1550 380 1750 430" stroke="url(#c-vidro)" stroke-width="5" fill="none"/>
    <path d="M-100 600C320 470 760 730 1160 560S1580 470 1750 520" stroke="url(#c-vidro)" stroke-width="10" fill="none" opacity=".5"/>
    <path d="M-50 800C300 650 650 690 980 760S1450 700 1650 640V1000H-50Z" fill="url(#c-m2)"/>
    <path d="M-50 860C260 720 620 730 900 800S1300 900 1650 820V1000H-50Z" fill="url(#c-m1)"/>
    <circle class="bolha" cx="190" cy="640" r="46" fill="url(#c-bolha)" stroke="#fff" stroke-opacity=".5"/>
    <circle class="bolha" cx="1380" cy="600" r="60" fill="url(#c-bolha)" stroke="#fff" stroke-opacity=".5"/>
    <circle class="bolha" cx="1480" cy="470" r="26" fill="url(#c-bolha)" stroke="#fff" stroke-opacity=".5"/>
  </svg>
</div>

<nav class="menu">
  <button class="logo" id="logo" aria-label="Baixai, seus cursos">
    <svg viewBox="0 0 32 32" aria-hidden="true"><defs>
      <linearGradient id="lg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#FFB347"/><stop offset=".55" stop-color="#FF7A1A"/><stop offset="1" stop-color="#C8461A"/></linearGradient>
      <linearGradient id="br" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".7"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>
      <path d="M8 3h16a2 2 0 0 1 2 2v24l-10-6.5L6 29V5a2 2 0 0 1 2-2z" fill="url(#lg)" stroke="#3A1A08" stroke-width="1.2"/>
      <path d="M8.5 4.5h15v8c-5 2-10 2-15 0z" fill="url(#br)"/>
      <path d="M16 8.5v8.5m-4-4 4 4.2 4-4.2" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>
    Baixai
  </button>
  <button class="item" id="irCursos">Cursos</button>
  <button class="item" id="irAjustes">Ajustes</button>
  <a class="item estrela" href="https://github.com/julianleno/baixai" target="_blank" rel="noopener">★ Dar estrela no GitHub</a>
  <div class="direita">
    <label class="papel">Papel de parede <select id="papel">
      <option value="aqua">Aqua</option><option value="y2k">Y2K</option><option value="ps2">PS2</option><option value="colina">Colina</option>
    </select></label>
    <button class="turbo" id="turbo" aria-pressed="false"><i class="led"></i><span id="turboTxt">Turbo</span></button>
    <span class="hora" id="login"></span>
    <span class="hora" id="relogio"></span>
  </div>
</nav>

<div class="pagina">
  <div id="aviso"></div>

  <!-- VITRINE -->
  <main id="inicio">
    <div class="cabeca">
      <h1>Seus cursos</h1>
      <p>Um curso baixa por vez. Ponha os outros na fila: cada um começa quando o anterior termina.</p>
    </div>
    <div class="grade" id="grade"></div>

    <section class="janela" id="ajustes" style="margin-top:48px">
      <div class="aba"><i class="fechar"></i><span>Painel de controle</span></div>
      <div class="barra"></div>
      <div class="corpo">
        <div class="campos">
          <div class="campo"><b>Pasta de download</b><code id="pastaAtual"></code>
            <label><input type="checkbox" id="moverPasta" checked> Levar junto o que já baixou</label>
            <div class="botoes"><button class="btn" id="escolherPasta">Escolher pasta…</button></div></div>
          <div class="campo"><b>Turbo sozinho à noite</b>
            <label><input type="checkbox" id="autoAtivo"> Ligar das <select id="ini" aria-label="Início do Turbo automático"></select> às <select id="fim" aria-label="Fim do Turbo automático"></select></label>
            <span class="hora" id="manual"></span></div>
          <div class="campo"><b>Velocidade</b>
            <label>Turbo baixa <select id="turboAulas" aria-label="Aulas ao mesmo tempo no Turbo"></select> aulas por vez</label>
            <label>Fora do Turbo, até <select id="leveKbps" aria-label="Limite de banda fora do Turbo">
              <option value="256">256 KB/s</option><option value="512">512 KB/s</option><option value="1024">1 MB/s</option>
              <option value="2048">2 MB/s</option><option value="5120">5 MB/s</option><option value="10240">10 MB/s</option></select></label></div>
          <div class="campo"><b>Segredos</b>
            <ul class="segredos">
              <li>↑ ↑ ↓ ↓ ← → ← → B A</li>
              <li>O logo gosta de cliques. Muitos cliques.</li>
              <li>O terminal do curso aceita comandos: comece por <code>help</code>.</li>
              <li>Tente fechar uma janela.</li>
              <li>Termine um curso com o painel aberto.</li>
            </ul></div>
        </div>
      </div>
    </section>
  </main>

  <!-- TELA DO CURSO -->
  <main id="curso" hidden>
    <button class="btn" id="voltar">◂ Seus cursos</button>
    <section class="janela" id="cJanela" style="margin-top:40px">
      <div class="aba"><i class="fechar"></i><span id="cAba"></span></div>
      <div class="barra"></div>
      <div class="corpo">
        <h1 id="cTitulo"></h1>
        <div class="lcd grande"><span id="cLcd" style="display:contents"></span><div class="letreiro" id="cLetreiro" hidden></div></div>
        <div class="progresso" id="cProgresso"><i></i></div>
        <div class="botoes" id="cBotoes"></div>
      </div>
    </section>
    <div class="duas">
      <section class="janela lista" style="margin-top:40px">
        <div class="aba"><i class="fechar"></i><span>Aulas</span></div>
        <div class="barra"></div>
        <div class="corpo rolagem">
          <label class="filtro"><input type="checkbox" id="pendentes"> Mostrar só o que falta</label>
          <table><thead><tr><th>Nome</th><th class="num">Aulas</th><th>Estado</th></tr></thead><tbody id="tabela"></tbody></table>
        </div>
      </section>
      <section class="janela" style="margin-top:40px" id="cTerminal">
        <div class="aba"><i class="fechar"></i><span>Terminal</span></div>
        <div class="barra"></div>
        <div class="corpo crt" id="term"><div id="termSaida"></div>
          <label class="linha entrada"><span class="prompt">voce@casa:~$</span><input id="termInput" autocomplete="off" spellcheck="false" aria-label="Comando do terminal (digite help)"></label></div>
      </section>
    </div>
  </main>
</div>
<div id="extras"></div>

<script>
const $ = id => document.getElementById(id);
const esc = t => String(t).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fmtVel = b => b >= 1048576 ? (b / 1048576).toFixed(1).replace('.', ',') + ' MB/s' : Math.round(b / 1024) + ' KB/s';
const fmtTempo = s => s < 3600 ? Math.max(1, Math.round(s / 60)) + ' min' : Math.floor(s / 3600) + 'h' + String(Math.round(s % 3600 / 60)).padStart(2, '0');
// "formacao-donos-de-grafica" (slug da Hotmart) -> "Formacao donos de grafica"
const nomeBonito = n => !n ? '' : /\s/.test(n) ? n : n.replace(/[-_]+/g, ' ').replace(/^./, c => c.toUpperCase());
const tres = n => String(n).padStart(3, '0');
const ABRIR = {
  video:'<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.5-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5z"/></svg>',
  pasta:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"><path d="M3 7.5A2.5 2.5 0 0 1 5.5 5H10l2 2.5h6.5A2.5 2.5 0 0 1 21 10v7.5a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z"/></svg>',
  baixar:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v11m-5-5 5 5 5-5M5 20h14"/></svg>',
  tirar:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>'
};
const JANELA = (aba, corpo, cls = '') => `<article class="janela ${cls}"><div class="aba"><i class="fechar"></i><span>${esc(aba)}</span></div><div class="barra"></div><div class="corpo">${corpo}</div></article>`;

let est = null, cursos = [], vendo = null, outro = null, confirmar = null, ocupado = false, turboAntes = null;
const abertos = new Set();
const DICA = ['Dica: ↑ ↑ ↓ ↓ ← → ← → B A.', 'Dica: o logo gosta de cliques. Muitos cliques.',
  'Dica: o terminal da tela do curso aceita comandos. Comece por help.', 'Dica: tente fechar uma janela.',
  'Dica: termine um curso com o painel aberto.'][Math.floor(Math.random() * 5)];

async function post(caminho, corpo){
  const r = await fetch(caminho, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(corpo || {})});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.erro || 'O painel recusou o pedido.');
  return j;
}
// Só mexe na página quando algo mudou, e devolve o foco: a atualização a cada 2 s não pode atrapalhar o teclado.
// O foco volta para o mesmo botão; se ele sumiu, para outro da mesma aula; senão, para a mesma posição
function pinta(el, html){
  if (el._html === html) return;
  const foco = document.activeElement, focaveis = () => [...el.querySelectorAll('button,tr.mod')], i = focaveis().indexOf(foco);
  const chave = b => b.id || JSON.stringify(b.dataset);
  el._html = html; el.innerHTML = html;
  if (i < 0) return;
  const novos = focaveis();
  (novos.find(b => chave(b) === chave(foco)) || novos.find(b => foco.dataset.i && b.dataset.i === foco.dataset.i)
    || novos[i] || novos.at(-1))?.focus({preventScroll: true});
}
const aviso = t => $('aviso').innerHTML = t ? `<div class="aviso" role="alert">${esc(t)}</div>` : '';
async function cmd(caminho, corpo){
  ocupado = true;
  try { const r = await post(caminho, corpo); aviso(''); return r; }
  catch (e) { aviso(e.message); }
  finally { ocupado = false; atualizar(); }
}
async function escolher(pasta, aulas){
  confirmar = null;
  const r = await cmd('/baixar_aulas', {pasta, aulas});
  // est e outro ainda são os de antes do pedido
  if (r?.na_fila && est.fila.includes(pasta) && !outro?.escolhidas) toast('Este curso já está na fila', 'Ele vai baixar inteiro, com estas aulas junto.', '+');
  else if (r?.na_fila) toast('A escolha entrou na fila', `Começa quando ${nomeBonito(est.curso)} terminar.`, '+');
  else if (r && est.rodando && !est.escolhidas) toast('Passou na frente', 'Baixa antes do resto do curso.', '+');
}
const textoEscolha = n => n === 1 ? 'Baixar a escolhida' : `Baixar as ${n} escolhidas`;
const pendente = a => a.status === 'falta' || a.status === 'falhou';
const escolhida = a => a.escolhida && a.status === 'falta';

/* ---------- navegação: #cursos ou #curso:<pasta> ---------- */
function rota(){
  const m = location.hash.match(/^#curso:(.+)$/);
  try { vendo = m ? decodeURIComponent(m[1]) : null; } catch { vendo = null; }
  $('curso').hidden = !vendo; $('inicio').hidden = !!vendo;
  outro = null; confirmar = null;
  if (vendo && est && vendo !== est.pasta_curso) carregarOutro();
  desenhar(); scrollTo(0, 0);
}
const abrirCurso = p => { location.hash = 'curso:' + encodeURIComponent(p); };
const irInicio = () => { location.hash = 'cursos'; };
let lendoOutro = false;
async function carregarOutro(){
  if (lendoOutro) return;
  lendoOutro = true;
  const pasta = vendo;
  try { const r = await post('/ver_curso', {pasta}); if (pasta === vendo) outro = r; }
  catch (e) { aviso(e.message); irInicio(); }
  finally { lendoOutro = false; }
  desenhar();
}

/* ---------- vitrine ---------- */
function vitrine(){
  let html = '';
  for (const c of cursos){
    const ativo = c.pasta === est.pasta_curso, rodando = ativo && est.rodando, vez = est.fila.indexOf(c.pasta) + 1;
    const feitas = ativo ? est.contagem.baixada : c.feitas, total = c.total;
    const p = total ? Math.round(feitas / total * 100) : 0, completo = total > 0 && feitas === total;
    const falhou = ativo ? est.contagem.falhou : 0;
    const estado = rodando && est.sem_internet ? ['', 'Sem internet. Continua sozinho quando voltar']
                 : rodando ? ['vivo', est.velocidade ? `Baixando a ${fmtVel(est.velocidade)}${est.eta_segundos ? `, termina em cerca de ${fmtTempo(est.eta_segundos)}` : ''}` : 'Baixando']
                 : completo ? ['ok', 'Completo'] : !total ? ['', 'Nenhuma aula liberada']
                 : vez ? ['', `Na fila (${vez}º), faltam ${total - feitas} aulas`]
                 : ['', `Pausado, faltam ${total - feitas} aulas${falhou ? ` (${falhou} com falha)` : ''}`];
    let botoes = `<span class="padrao"><button class="btn" data-abrir="${esc(c.pasta)}">Abrir</button></span>`;
    if (rodando) botoes += '<button class="btn" data-pausar>Pausar</button>';
    else if (vez) botoes += `<button class="btn" data-tirar="${esc(c.pasta)}">Tirar da fila</button>`;
    else if (!completo && total) botoes += ativo ? `<button class="btn" data-rodar>${est.escolhidas ? textoEscolha(est.escolhidas) : 'Continuar'}</button>` : `<button class="btn" data-baixar="${esc(c.pasta)}">${c.escolhidas ? textoEscolha(c.escolhidas) : 'Baixar este'}</button>`;
    const pergunta = confirmar === c.pasta && est.rodando ? `<div class="confirma" role="status"><strong>Outro curso está baixando</strong>
      Na fila, este começa quando ${esc(nomeBonito(est.curso))} terminar. Baixar agora pausa o outro.
      <div class="botoes"><span class="padrao"><button class="btn" data-fila="${esc(c.pasta)}">Pôr na fila</button></span><button class="btn" data-sim="${esc(c.pasta)}">Baixar agora</button><button class="btn" data-nao>Cancelar</button></div></div>` : '';
    html += JANELA(c.pasta, `<h2>${esc(nomeBonito(c.nome))}</h2>
      <div class="lcd"><b>${tres(feitas)}</b><span class="apagado">/${total} aulas</span><span>${p}%</span></div>
      <div class="progresso ${rodando ? 'anda' : completo ? 'ok' : ''}" style="--p:${p}%"><i></i></div>
      <div class="mods" aria-hidden="true">${c.modulos.map(m => `<i style="--p:${m}%"></i>`).join('')}</div>
      <div class="estado ${estado[0]}">${esc(estado[1])}</div>
      ${pergunta || `<div class="botoes">${botoes}</div>`}`, ativo ? 'ativa' : '');
  }
  html += JANELA('LEIA-ME', `<h2>${cursos.length ? 'Adicionar outro curso' : 'Adicionar um curso'}</h2><ol>
    <li>Abra uma aula do curso na Hotmart.</li><li>Clique na extensão <b>Baixai</b>.</li><li>Clique em <b>Enviar curso para o painel</b>.</li></ol>
    <p class="psiu"><b>Psiu:</b> esta página tem 5 segredos. ${esc(DICA)}</p>
    <p class="psiu"><b>Curtiu?</b> <a href="https://github.com/julianleno/baixai" target="_blank" rel="noopener">Dê uma estrela no GitHub</a>. É de graça e ajuda mais gente a achar o Baixai.</p>`, 'leiame');
  pinta($('grade'), html);
}
$('grade').onclick = e => {
  const b = e.target.closest('button'); if (!b) return;
  if (b.dataset.abrir) abrirCurso(b.dataset.abrir);
  else if (b.dataset.pausar !== undefined) cmd('/pausar');
  else if (b.dataset.rodar !== undefined) cmd('/rodar');
  else if (b.dataset.baixar){ if (est.rodando){ confirmar = b.dataset.baixar; vitrine(); } else cmd('/baixar_curso', {pasta: b.dataset.baixar}); }
  else if (b.dataset.nao !== undefined){ confirmar = null; vitrine(); }
  else if (b.dataset.sim){ confirmar = null; cmd('/baixar_curso', {pasta: b.dataset.sim}); }
  else if (b.dataset.fila){ confirmar = null; cmd('/enfileirar', {pasta: b.dataset.fila}); }
  else if (b.dataset.tirar) cmd('/tirar_da_fila', {pasta: b.dataset.tirar});
};

/* ---------- tela do curso ---------- */
function porModulo(aulas){
  const mods = new Map();
  aulas.forEach((a, i) => { a.i = i; if (!mods.has(a.modulo)) mods.set(a.modulo, []); mods.get(a.modulo).push(a); });
  return mods;
}
const SELO = {baixada:['ok','Baixada'], baixando:['vai','Baixando'], falhou:['erro','Falhou'], falta:['','Falta']};

function telaCurso(){
  const ativo = vendo === est.pasta_curso, d = ativo ? est : outro;
  if (!d){ pinta($('cBotoes'), ''); return; }
  const c = d.contagem, total = d.aulas.length, p = total ? Math.round(c.baixada / total * 100) : 0;
  const rodando = ativo && est.rodando, completo = total > 0 && c.baixada === total;
  $('cJanela').classList.toggle('ativa', ativo);
  $('cAba').textContent = vendo;
  $('cTitulo').textContent = nomeBonito(d.curso);
  const vivas = d.aulas.filter(a => a.status === 'baixando');
  pinta($('cLcd'), `<b>${tres(c.baixada)}</b><span class="apagado">/${total} aulas</span>` +
    (rodando ? `<span>${est.sem_internet ? 'sem internet' : est.velocidade ? fmtVel(est.velocidade) : 'começando'}</span>${est.eta_segundos ? `<span class="apagado">fim em ~${fmtTempo(est.eta_segundos)}</span>` : ''}` : `<span>${p}%</span>`));
  $('cLetreiro').hidden = !vivas.length;
  pinta($('cLetreiro'), `<span>baixando: ${esc(vivas.map(a => a.titulo).join('  +++  '))}</span>`);
  $('cProgresso').className = 'progresso' + (rodando ? ' anda' : completo ? ' ok' : '');
  $('cProgresso').style.setProperty('--p', p + '%');

  let botoes = '';
  const naFila = est.fila.includes(vendo), n = d.escolhidas;
  const tudo = n ? `<button class="btn" id="bTudo" ${ativo && est.token_vencido ? 'disabled' : ''}>Baixar o curso todo</button>` : '';
  if (ativo){
    botoes = rodando ? '<span class="padrao"><button class="btn" id="bPausar">Pausar</button></span>'
           : `<span class="padrao"><button class="btn" id="bRodar" ${completo || est.token_vencido ? 'disabled' : ''}>${n ? textoEscolha(n) : c.baixada ? 'Continuar' : 'Começar'}</button></span>`;
    botoes += tudo;
    if (c.falhou) botoes += `<button class="btn" id="bFalhas">Tentar ${c.falhou === 1 ? 'a falha' : `as ${c.falhou} falhas`} de novo</button>`;
  } else if (naFila){
    botoes = '<button class="btn" id="bTirar">Tirar da fila</button><button class="btn" id="bSim">Baixar agora</button>';
  } else if (confirmar === vendo + '/tudo' && est.rodando){
    botoes = `<div class="confirma" role="status"><strong>Outro curso está baixando</strong>
      Baixar este curso todo agora pausa ${esc(nomeBonito(est.curso))}.
      <div class="botoes"><button class="btn" id="bTudoSim">Baixar agora</button><button class="btn" id="bNao">Cancelar</button></div></div>`;
  } else if (!completo && total){
    botoes = confirmar === vendo && est.rodando ? `<div class="confirma" role="status"><strong>Outro curso está baixando</strong>
      Na fila, este começa quando ${esc(nomeBonito(est.curso))} terminar. Baixar agora pausa o outro.
      <div class="botoes"><span class="padrao"><button class="btn" id="bFila">Pôr na fila</button></span><button class="btn" id="bSim">Baixar agora</button><button class="btn" id="bNao">Cancelar</button></div></div>`
      : `<span class="padrao"><button class="btn" id="bBaixar">${n ? textoEscolha(n) : 'Baixar este'}</button></span>${tudo}`;
  }
  pinta($('cBotoes'), botoes);
  const on = (id, f) => { if ($(id)) $(id).onclick = f; };
  on('bPausar', () => cmd('/pausar')); on('bRodar', () => cmd('/rodar')); on('bFalhas', () => cmd('/tentar_falhas'));
  const rodarTudo = () => { confirmar = null; cmd('/rodar_tudo', {pasta: vendo}); };
  on('bTudo', () => { if (!ativo && est.rodando){ confirmar = vendo + '/tudo'; telaCurso(); } else rodarTudo(); }); on('bTudoSim', rodarTudo);
  on('bBaixar', () => { if (est.rodando){ confirmar = vendo; telaCurso(); } else cmd('/baixar_curso', {pasta: vendo}); });
  on('bNao', () => { confirmar = null; telaCurso(); }); on('bSim', () => { confirmar = null; cmd('/baixar_curso', {pasta: vendo}); });
  on('bFila', () => { confirmar = null; cmd('/enfileirar', {pasta: vendo}); }); on('bTirar', () => cmd('/tirar_da_fila', {pasta: vendo}));

  tabela(d.aulas, ativo);
  $('cTerminal').hidden = !ativo;
  if (ativo) terminal(vivas);
}

function tabela(aulas, ativo){
  const so = $('pendentes').checked;
  $('tabela').pasta = vendo;  // ao trocar de curso, a lista antiga fica na tela até a nova chegar
  let html = '', n = 0;
  for (const [nome, lista] of porModulo(aulas)){
    n++;
    const feitas = lista.filter(a => a.status === 'baixada').length;
    const vis = so ? lista.filter(a => a.status !== 'baixada') : lista;
    if (!vis.length) continue;
    const st = lista.some(a => a.status === 'baixando') ? 'baixando' : lista.some(a => a.status === 'falhou') ? 'falhou'
             : feitas === lista.length ? 'baixada' : 'falta';
    const aberto = abertos.has(nome);
    html += `<tr class="mod" role="button" tabindex="0" data-m="${esc(nome)}" aria-expanded="${aberto}"><td>${aberto ? '▾' : '▸'} ${String(n).padStart(2, '0')} ${esc(nome)}</td><td class="num">${feitas}/${lista.length}</td><td><span class="selo ${SELO[st][0]}">${feitas === lista.length ? 'Completo' : SELO[st][1]}</span></td></tr>`;
    if (!aberto) continue;
    const livres = lista.filter(a => pendente(a) && !escolhida(a)).map(a => a.i);
    if (livres.length) html += `<tr><td class="recuo" colspan="3"><button class="btn" id="mod${n}" data-t="modulo" data-aulas="${livres}">Baixar só este módulo (${livres.length} ${livres.length === 1 ? 'aula' : 'aulas'})</button></td></tr>`;
    for (const a of vis){
      let acoes = '';
      if (ativo && a.video && a.status === 'baixada') acoes += `<button class="acao" data-i="${a.i}" data-t="video" aria-label="Assistir ${esc(a.titulo)}" title="Assistir">${ABRIR.video}</button>`;
      if (ativo && a.status !== 'falta') acoes += `<button class="acao" data-i="${a.i}" data-t="pasta" aria-label="Abrir a pasta de ${esc(a.titulo)}" title="Abrir a pasta">${ABRIR.pasta}</button>`;
      if (escolhida(a)) acoes += `<button class="acao" data-i="${a.i}" data-t="tirar" aria-label="Não baixar ${esc(a.titulo)}" title="Tirar da escolha">${ABRIR.tirar}</button>`;
      else if (pendente(a)) acoes += `<button class="acao" data-i="${a.i}" data-t="baixar" aria-label="Baixar ${esc(a.titulo)}" title="Baixar só esta aula">${ABRIR.baixar}</button>`;
      const info = a.status === 'baixando' ? ` ${Math.floor(a.pct || 0)}%` : '';
      html += `<tr><td class="recuo">${esc(a.titulo)}${a.motivo ? `<br><span class="selo erro">${esc(a.motivo)}</span>` : ''}</td><td class="num">${acoes}</td><td><span class="selo ${SELO[a.status][0]}">${escolhida(a) ? 'Escolhida' : SELO[a.status][1]}${info}</span></td></tr>`;
    }
  }
  pinta($('tabela'), html || `<tr><td colspan="3">${aulas.length ? 'Tudo baixado.' : 'Nenhuma aula liberada neste curso.'}</td></tr>`);
}
$('tabela').onclick = e => {
  const b = e.target.closest('button'), t = b?.dataset.t, pasta = $('tabela').pasta;
  if (['baixar', 'tirar', 'modulo'].includes(t)){
    if (e.detail > 1) return;  // clique duplo: o segundo cairia no botão que desfaz o primeiro
    if (t === 'tirar') cmd('/tirar_aula', {pasta, indice: +b.dataset.i});
    else escolher(pasta, (b.dataset.aulas || b.dataset.i).split(',').map(Number));
    return;
  }
  if (b){ post('/abrir', {indice: +b.dataset.i, tipo: t}).then(r => aviso(r.ok ? '' : 'Não achei o arquivo. Ele foi movido ou apagado?')).catch(x => aviso(x.message)); return; }
  const tr = e.target.closest('tr.mod');
  if (tr){ abertos.has(tr.dataset.m) ? abertos.delete(tr.dataset.m) : abertos.add(tr.dataset.m); telaCurso(); }
};
$('tabela').onkeydown = e => {
  if (e.target.matches('tr.mod') && (e.key === 'Enter' || e.key === ' ')){ e.preventDefault(); e.target.click(); }
};
$('pendentes').onchange = () => telaCurso();

const barra = p => '#'.repeat(Math.round(p / 5)) + '.'.repeat(20 - Math.round(p / 5));
function terminal(vivas){
  const modo = est.modo === 'turbo' ? '--turbo' : '--leve';
  let html = `<div class="linha"><span class="prompt">voce@casa:~$</span> baixai ${est.rodando ? 'rodar ' + modo : 'status'}</div>`;
  if (est.rodando){
    html += `<div class="linha cinza">curso: ${esc(est.pasta_curso)}, ${est.modo === 'turbo' ? est.modos.turbo_aulas + ' aulas por vez' : '1 aula por vez, sem pesar no PC'}</div>`;
    html += est.sem_internet ? '<div class="linha erro">sem internet. tentando de novo a cada 20 s…</div>' : vivas.length ? vivas.map(a => `<div class="linha">${esc(a.titulo)}</div><div class="linha">[${barra(a.pct || 0)}] ${String(Math.floor(a.pct || 0)).padStart(3)}%</div>`).join('')
                         : '<div class="linha cinza">pegando o link do próximo vídeo…</div>';
  } else {
    const c = est.contagem;
    html += `<div class="linha cinza">pausado. ${c.baixada} baixadas, ${c.falta} faltam${c.falhou ? `, ${c.falhou} falharam` : ''}.</div>`;
    for (const a of est.aulas.filter(a => a.status === 'falhou').slice(0, 4)) html += `<div class="linha erro">x ${esc(a.titulo)}: ${esc(a.motivo)}</div>`;
  }
  pinta($('termSaida'), html + historico.join(''));
}

/* ---------- topo e ajustes ---------- */
for (const s of [$('ini'), $('fim')]) for (let h = 0; h < 24; h++) s.add(new Option(h + 'h', h));
for (let n = 1; n <= 6; n++) $('turboAulas').add(new Option(n, n));
const modos = () => cmd('/modos', {turbo_aulas: +$('turboAulas').value, leve_kbps: +$('leveKbps').value});
$('turboAulas').onchange = modos; $('leveKbps').onchange = modos;
const auto = () => cmd('/auto', {ativo: $('autoAtivo').checked, inicio: +$('ini').value, fim: +$('fim').value});
$('autoAtivo').onchange = auto; $('ini').onchange = auto; $('fim').onchange = auto;
$('turbo').onclick = () => cmd('/turbo', {ligado: $('turbo').getAttribute('aria-pressed') !== 'true'});
$('escolherPasta').onclick = async () => {
  const b = $('escolherPasta'), antes = b.textContent;
  b.disabled = true; b.textContent = 'Escolha na janela que abriu'; ocupado = true;
  try {
    const r = await post('/escolher_pasta');
    if (r.pasta){ b.textContent = $('moverPasta').checked ? 'Movendo os arquivos…' : 'Trocando…';
      await post('/pasta', {pasta: r.pasta, mover: $('moverPasta').checked}); aviso(''); }
  } catch (e) { aviso(e.message); }
  finally { b.disabled = false; b.textContent = antes; ocupado = false; atualizar(); }
};
$('logo').onclick = irInicio; $('irCursos').onclick = irInicio; $('voltar').onclick = irInicio;
$('irAjustes').onclick = () => { irInicio(); setTimeout(() => $('ajustes').scrollIntoView({behavior:'smooth'}), 50); };

function papel(p){ document.body.dataset.papel = p; $('papel').value = p; try { localStorage.setItem('baixai-papel', p); } catch {} }
$('papel').onchange = e => papel(e.target.value);
let salvo = null; try { salvo = localStorage.getItem('baixai-papel'); } catch {}
papel(['aqua','y2k','ps2','colina'].includes(salvo) ? salvo : 'aqua');
const hora = () => { $('relogio').textContent = new Date().toLocaleTimeString('pt-BR', {hour:'2-digit', minute:'2-digit'}); };
setInterval(hora, 10000); hora();

function topo(){
  const turbo = est.modo === 'turbo', md = est.modos || {turbo_aulas: 3, leve_kbps: 1024};
  $('turbo').setAttribute('aria-pressed', turbo);
  $('turboTxt').textContent = turbo ? 'Turbo ligado' : 'Turbo desligado';
  $('turbo').title = turbo ? `${md.turbo_aulas} aulas por vez, sem limite de banda` : `1 aula por vez, até ${fmtVel(md.leve_kbps * 1024).replace(',0', '')}, sem pesar no PC`;
  if (turboAntes === false && turbo){ document.body.classList.remove('acendeu'); void document.body.offsetWidth; document.body.classList.add('acendeu'); }
  turboAntes = turbo;
  $('login').textContent = est.token_valido_ate ? 'login até ' + est.token_valido_ate.slice(0, 5) : '';
  if (!ocupado){
    const a = est.turbo_auto || {};
    $('autoAtivo').checked = !!a.ativo; $('ini').value = a.inicio ?? 0; $('fim').value = a.fim ?? 7;
    if (document.activeElement !== $('turboAulas')) $('turboAulas').value = md.turbo_aulas;
    if (document.activeElement !== $('leveKbps')) $('leveKbps').value = md.leve_kbps;
  }
  if (est.pasta) $('pastaAtual').textContent = est.pasta;
  $('manual').textContent = est.turbo_manual_ate ? (est.turbo_manual_ate === 'sem prazo' ? 'Sua escolha manual do Turbo vale até você mudar.' : `Sua escolha manual do Turbo vale até ${est.turbo_manual_ate}.`) : '';
}

// Redesenhar entre o apertar e o soltar do mouse engole o clique
let apertado = false;
addEventListener('pointerdown', e => { apertado = !!e.target.closest?.('button,tr.mod'); }, true);
for (const ev of ['pointerup', 'pointercancel']) addEventListener(ev, () => setTimeout(() => { apertado = false; }), true);

function desenhar(){
  if (!est || apertado) return;
  topo();
  if (vendo) telaCurso(); else vitrine();
}

let falhasSeguidas = 0, buscando = false, deNovo = false;
async function atualizar(){
  if (buscando){ deNovo = true; return; }
  buscando = true;
  try {
    const [e, c] = await Promise.all([fetch('/estado').then(r => r.json()), fetch('/cursos').then(r => r.json())]);
    est = e; cursos = c; falhasSeguidas = 0;
    const atual = $('aviso').textContent;
    if (est.token_vencido) aviso('O login da Hotmart venceu. Abra qualquer aula da Hotmart com a extensão ligada: o login novo chega sozinho e o download continua. O que já baixou continua salvo.');
    else if (atual.startsWith('O login') || atual.startsWith('O painel parou')) aviso('');
    if (vendo && vendo === est.pasta_curso) outro = null;
    else if (vendo) carregarOutro();
    conquistas();
    desenhar();
  } catch {
    if (++falhasSeguidas >= 2) aviso('O painel parou de responder. Abra de novo com: python painel.py');
  } finally {
    buscando = false;
    if (deNovo){ deNovo = false; atualizar(); }
  }
}
/* ---------- easter eggs ---------- */
let audio = null;
function bip(notas, dur = .09, tipo = 'square'){
  try {
    audio = audio || new (window.AudioContext || window.webkitAudioContext)();
    notas.forEach((f, i) => {
      const o = audio.createOscillator(), g = audio.createGain(), t = audio.currentTime + i * dur;
      o.type = tipo; o.frequency.value = f; g.gain.setValueAtTime(.06, t); g.gain.exponentialRampToValueAtTime(.001, t + dur * .95);
      o.connect(g).connect(audio.destination); o.start(t); o.stop(t + dur);
    });
  } catch {}
}
function toast(titulo, texto, icone = '!'){
  const el = document.createElement('div');
  el.className = 'toast egg'; el.setAttribute('role', 'status');
  el.innerHTML = `<span class="trofeu">${esc(icone)}</span><span><b>${esc(titulo)}</b><small>${esc(texto)}</small></span>`;
  $('extras').appendChild(el); setTimeout(() => el.remove(), 5200);
}
function chuvaDeDisquetes(){
  const cores = ['#3366CC', '#FF7A1A', '#2E9E4E', '#C8323C', '#9B5DE5', '#111111'];
  for (let i = 0; i < 28; i++){
    const d = document.createElement('div'), cor = cores[i % cores.length];
    d.className = 'disquete egg';
    d.style.left = Math.random() * 100 + 'vw'; d.style.animationDuration = 2.5 + Math.random() * 2.5 + 's'; d.style.animationDelay = Math.random() * 1.5 + 's';
    d.innerHTML = `<svg viewBox="0 0 24 24"><path d="M3 3h15l3 3v15H3z" fill="${cor}" stroke="#111"/><rect x="7" y="3" width="9" height="6" fill="#ddd" stroke="#111"/><rect x="12" y="4" width="2" height="4" fill="#111"/><rect x="6" y="13" width="12" height="8" fill="#fff" stroke="#111"/></svg>`;
    $('extras').appendChild(d); setTimeout(() => d.remove(), 6000);
  }
}

// 1. Código Konami: modo fliperama
const KONAMI = ['ArrowUp','ArrowUp','ArrowDown','ArrowDown','ArrowLeft','ArrowRight','ArrowLeft','ArrowRight','b','a'];
let konami = 0;
function fliperama(){
  const liga = document.body.classList.toggle('arcade');
  bip(liga ? [523, 659, 784, 1047, 784, 1047] : [784, 523, 392], .08);
  toast(liga ? 'Trapaça ativada' : 'Trapaça desativada', liga ? 'Modo fliperama: 30 vidas extras (só de enfeite).' : 'De volta ao modo normal.', liga ? '30' : '0');
}
addEventListener('keydown', e => {
  if (e.target.id === 'termInput') return;
  const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
  konami = k === KONAMI[konami] ? konami + 1 : (k === KONAMI[0] ? 1 : 0);
  if (konami === KONAMI.length){ konami = 0; fliperama(); }
}, true);

// 2. Sete cliques no logo: o Marquinho aparece
const FALAS = [
  'Oi! Eu sou o Marquinho. Marco página, e agora marco presença.',
  'Parece que você está baixando um curso. Quer ajuda? Brincadeira, eu só sei apontar pra baixo.',
  'Dica: deixe o Turbo sozinho à noite e acorde com tudo baixado.',
  'Baixou? Agora assiste, hein. Curso parado na pasta não ensina nada.',
  'Esse painel roda inteiro no seu computador. Nada sai daqui.',
  'Experimente digitar help no terminal da tela do curso.',
  'Já tentou o código Konami? Cima, cima, baixo, baixo...',
];
let cliques = [], fala = 0;
$('logo').addEventListener('click', () => {
  const agora = Date.now();
  cliques = cliques.filter(t => agora - t < 3000).concat(agora);
  if (cliques.length < 7) return;
  cliques = [];
  $('extras').querySelector('.mascote')?.remove();
  const m = document.createElement('div');
  m.className = 'mascote egg'; m.title = 'Clique para o Marquinho ir embora';
  m.innerHTML = `<div class="balao">${esc(FALAS[fala++ % FALAS.length])}</div>
    <svg viewBox="0 0 32 36" aria-hidden="true"><path d="M8 3h16a2 2 0 0 1 2 2v26l-10-6.5L6 31V5a2 2 0 0 1 2-2z" fill="#FF7A1A" stroke="#3A1A08" stroke-width="1.2"/>
    <circle cx="12.5" cy="12" r="3" fill="#fff"/><circle cx="19.5" cy="12" r="3" fill="#fff"/><circle cx="13" cy="12.6" r="1.4" fill="#111"/><circle cx="20" cy="12.6" r="1.4" fill="#111"/>
    <path d="M12.5 18c2 2 5 2 7 0" stroke="#3A1A08" stroke-width="1.4" fill="none" stroke-linecap="round"/></svg>`;
  m.onclick = () => m.remove();
  $('extras').appendChild(m); bip([392, 523, 659], .07, 'triangle');
});

// 3. Fechar uma janela: ela treme e o Mac apita
document.addEventListener('click', e => {
  const f = e.target.closest('.fechar'); if (!f) return;
  const j = f.closest('.janela');
  j.classList.remove('treme'); void j.offsetWidth; j.classList.add('treme');
  bip([880, 660], .07);
});

// 4. Conquista quando um curso chega a 100% com o painel aberto
const vistos = {};
function conquistas(){
  for (const c of cursos){
    const ativo = c.pasta === est.pasta_curso, feitas = ativo ? est.contagem.baixada : c.feitas;
    const completo = c.total > 0 && feitas === c.total;
    if (vistos[c.pasta] === false && completo){
      toast('Conquista desbloqueada', `Curso zerado: ${nomeBonito(c.nome)}`, '100');
      bip([523, 659, 784, 1047, 1319], .11, 'triangle'); chuvaDeDisquetes();
    }
    vistos[c.pasta] = completo;
  }
}

// 5. Terminal que aceita comandos
const historico = [];
const linha = (t, cls = '') => historico.push(`<div class="linha ${cls}">${esc(t)}</div>`);
const VACA = t => [' ' + '_'.repeat(t.length + 2), `< ${t} >`, ' ' + '-'.repeat(t.length + 2),
  '        \\   ^__^', '         \\  (oo)\\_______', '            (__)\\       )\\/\\', '                ||----w |', '                ||     ||'].join('\n');
function matrix(){
  const tela = $('term'), cv = document.createElement('canvas'), ctx = cv.getContext('2d');
  cv.width = tela.clientWidth; cv.height = tela.clientHeight; tela.appendChild(cv);
  const cols = Array(Math.ceil(cv.width / 14)).fill(0), letras = 'BAIXAI01アイウエオカキクケコ';
  const id = setInterval(() => {
    ctx.fillStyle = 'rgba(5,8,6,.18)'; ctx.fillRect(0, 0, cv.width, cv.height); ctx.fillStyle = '#9DFFB0'; ctx.font = '16px VT323, monospace';
    cols.forEach((y, i) => { ctx.fillText(letras[Math.floor(Math.random() * letras.length)], i * 14, y);
      cols[i] = y > cv.height && Math.random() > .95 ? 0 : y + 16; });
  }, 50);
  setTimeout(() => { clearInterval(id); cv.remove(); }, 6000);
}
const COMANDOS = {
  help: () => linha('comandos: ls, fila, status, rodar, pausar, baixar <parte do nome da aula>, turbo, clear, cowsay <texto>, matrix, versao, exit', 'cinza'),
  ajuda: () => COMANDOS.help(),
  ls: () => cursos.forEach(c => linha(`${c.pasta}/   ${c.pasta === est.pasta_curso ? est.contagem.baixada : c.feitas}/${c.total} aulas`)),
  fila: () => est.fila.length ? est.fila.forEach((p, i) => linha(`${i + 1}. ${p}`)) : linha('fila vazia. ponha cursos pela tela Seus cursos.', 'cinza'),
  status: () => { const c = est.contagem; linha(`${c.baixada} baixadas, ${c.falta} faltam, ${c.falhou} falharam. ${est.rodando ? 'Baixando.' : 'Parado.'}`); },
  rodar: () => { linha('ok, rodando.', 'cinza'); cmd('/rodar'); },
  pausar: () => { linha('ok, pausado.', 'cinza'); cmd('/pausar'); },
  baixar: arg => {
    const limpa = t => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    if (!arg) return linha('diga um pedaço do nome: baixar <parte do nome da aula>', 'cinza');
    let achei = est.aulas.flatMap((a, i) => pendente(a) && limpa(a.titulo).includes(limpa(arg)) ? [{i, titulo: a.titulo}] : []);
    const iguais = achei.filter(a => limpa(a.titulo) === limpa(arg));
    if (iguais.length === 1) achei = iguais;  // "aula 1" não pode esbarrar em "Aula 10"
    if (!achei.length) return linha(`nenhuma aula pendente com "${arg}".`, 'erro');
    if (achei.length === 1){ linha(`ok, escolhida: ${achei[0].titulo}`, 'cinza'); escolher(est.pasta_curso, [achei[0].i]); return; }
    linha(`${achei.length} aulas pendentes com "${arg}". Digite mais do nome:`, 'cinza');
    achei.slice(0, 5).forEach(a => linha(`  ${a.titulo}`));
    if (achei.length > 5) linha(`  e mais ${achei.length - 5}`, 'cinza');
  },
  turbo: () => { const liga = est.modo !== 'turbo'; linha(liga ? 'turbo ligado. segura!' : 'turbo desligado.', 'cinza'); cmd('/turbo', {ligado: liga}); },
  clear: () => { historico.length = 0; }, limpar: () => { historico.length = 0; },
  cowsay: arg => linha(VACA((arg || 'baixa aí').slice(0, 40))),
  matrix: () => matrix(),
  versao: () => linha('Baixai 2.1.0, codinome Bondi. Feito com café e nostalgia.'),
  exit: () => linha('você não pode sair. Ainda tem aula pra baixar.', 'erro'),
  whoami: () => linha('voce. Dono(a) dos cursos que comprou.'),
  konami: () => { linha('cima, cima, baixo, baixo, esquerda, direita, esquerda, direita, B, A', 'cinza'); fliperama(); },
};
$('termInput').addEventListener('keydown', e => {
  if (e.key !== 'Enter') return;
  const texto = e.target.value.trim(); e.target.value = '';
  if (!texto) return;
  historico.push(`<div class="linha"><span class="prompt">voce@casa:~$</span> ${esc(texto)}</div>`);
  const [nome, ...resto] = texto.split(/\s+/), arg = resto.join(' ');
  const c = nome.toLowerCase().replace(/^baixai$/, resto[0] ? resto[0].toLowerCase() : 'help');
  if (c === 'sudo') linha('voce nao esta no arquivo sudoers. Este incidente sera reportado.', 'erro');
  else if (c === 'rm') linha('nem pensar. Seus cursos ficam.', 'erro');
  else if (COMANDOS[c]) COMANDOS[c](nome.toLowerCase() === 'baixai' ? resto.slice(1).join(' ') : arg);
  else linha(`comando não encontrado: ${nome}. Digite help.`, 'erro');
  while (historico.length > 40) historico.shift();
  if (est) terminal(est.aulas.filter(a => a.status === 'baixando'));
  $('term').scrollTop = $('term').scrollHeight;
});

addEventListener('hashchange', rota);
rota(); atualizar(); setInterval(atualizar, 2000);
</script>
</body>
</html>
"""


def criar_servidor(motor, porta=PORTA):
    permitidas = set()

    class Handler(BaseHTTPRequestHandler):
        def _responder(self, status, corpo=b'', tipo='application/json'):
            self.send_response(status)
            self.send_header('Content-Type', f'{tipo}; charset=utf-8')
            origin = self.headers.get('Origin', '')
            if origin.startswith('chrome-extension://'):
                self.send_header('Access-Control-Allow-Origin', origin)
            self.end_headers()
            self.wfile.write(corpo)

        def _host_ok(self):
            # Bloqueia DNS rebinding: só aceita quem chamou pelo endereço local
            return self.headers.get('Host', '').split(':')[0] in ('127.0.0.1', 'localhost')

        def do_OPTIONS(self):
            if not self.headers.get('Origin', '').startswith('chrome-extension://'):
                return self._responder(403)
            self.send_response(204)
            self.send_header('Access-Control-Allow-Origin', self.headers['Origin'])
            self.send_header('Access-Control-Allow-Methods', 'GET, POST')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type')
            self.end_headers()

        def do_GET(self):
            if not self._host_ok():
                return self._responder(403)
            if self.path == '/':
                return self._responder(200, PAGINA.encode('utf-8'), 'text/html')
            if self.path == '/estado':
                return self._responder(200, json.dumps(motor.estado(), ensure_ascii=False).encode('utf-8'))
            if self.path == '/cursos':
                try:
                    return self._responder(200, json.dumps(motor.cursos(), ensure_ascii=False).encode('utf-8'))
                except Exception as e:
                    return self._responder(500, json.dumps({'erro': str(e)}, ensure_ascii=False).encode('utf-8'))
            self._responder(404)

        def do_POST(self):
            origin = self.headers.get('Origin', '')
            if not self._host_ok() or not (origin in permitidas or origin.startswith('chrome-extension://')):
                return self._responder(403, b'{"erro": "origem recusada"}')
            try:
                tamanho = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                tamanho = -1
            if tamanho < 0:
                return self._responder(400, b'{"erro": "Content-Length invalido"}')
            if tamanho > LIMITE_CORPO:
                return self._responder(413)
            try:
                corpo = json.loads(self.rfile.read(tamanho) or b'{}')
            except ValueError:
                return self._responder(400, b'{"erro": "JSON invalido"}')
            acoes = {
                '/curso': lambda: motor.carregar_curso(corpo),
                '/rodar': motor.rodar,
                '/pausar': motor.parar,
                '/tentar_falhas': motor.tentar_falhas,
                '/turbo': lambda: motor.definir_turbo(bool(corpo.get('ligado'))),
                '/auto': lambda: motor.definir_auto(corpo.get('ativo', True), corpo.get('inicio', 0), corpo.get('fim', 7)),
                '/modos': lambda: motor.definir_modos(corpo.get('turbo_aulas', 3), corpo.get('leve_kbps', 1024)),
                '/login': lambda: motor.atualizar_login(corpo.get('token', '')),
                '/abrir': lambda: motor.abrir(corpo.get('indice'), corpo.get('tipo', 'pasta')),
                '/pasta': lambda: motor.definir_pasta(corpo.get('pasta', ''), bool(corpo.get('mover', True))),
                '/escolher_pasta': lambda: {'pasta': escolher_pasta(motor.raiz)},
                '/ver_curso': lambda: motor.ver_curso(corpo.get('pasta', '')),
                '/baixar_curso': lambda: motor.baixar_curso(corpo.get('pasta', '')),
                '/enfileirar': lambda: {'na_fila': motor.enfileirar(corpo.get('pasta', ''))},
                '/baixar_aulas': lambda: motor.baixar_aulas(corpo.get('pasta', ''), corpo.get('aulas')),
                '/tirar_aula': lambda: motor.tirar_aula(corpo.get('pasta', ''), corpo.get('indice')),
                '/rodar_tudo': lambda: motor.rodar_tudo(corpo.get('pasta', '')),
                '/tirar_da_fila': lambda: motor.tirar_da_fila(corpo.get('pasta', '')),
            }
            if self.path not in acoes:
                return self._responder(404)
            try:
                resultado = acoes[self.path]()
            except Exception as e:  # responde o erro em vez de derrubar a conexão
                return self._responder(500, json.dumps({'erro': str(e)}, ensure_ascii=False).encode('utf-8'))
            resposta = resultado if isinstance(resultado, dict) else {'ok': resultado is not False}
            self._responder(200, json.dumps(resposta, ensure_ascii=False).encode('utf-8'))

        def log_message(self, *args):
            pass

    srv = ThreadingHTTPServer(('127.0.0.1', porta), Handler)
    srv.daemon_threads = True
    real = srv.server_address[1]
    permitidas.update({f'http://127.0.0.1:{real}', f'http://localhost:{real}'})
    return srv


def escolher_pasta(inicial):
    """Abre a janela de escolher pasta do Windows (num processo à parte) e devolve a escolhida ('' se cancelou)."""
    python = os.path.join(os.path.dirname(sys.executable), 'python.exe')
    codigo = ("import sys, tkinter; from tkinter import filedialog; r = tkinter.Tk(); r.withdraw(); "
              "r.attributes('-topmost', True); "
              "print(filedialog.askdirectory(initialdir=sys.argv[1], title='Pasta de download do Baixai') or '')")
    r = subprocess.run([python if os.path.isfile(python) else sys.executable, '-c', codigo, inicial],
                       capture_output=True, text=True, encoding='utf-8', timeout=900,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    escolhida = r.stdout.strip()
    return os.path.normpath(escolhida) if escolhida else ''


def _painel_ja_aberto():
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{PORTA}/estado', timeout=2) as r:
            return r.status == 200
    except OSError:
        return False


def _pasta_inicializar():
    return os.path.join(os.environ['APPDATA'], 'Microsoft', 'Windows', 'Start Menu', 'Programs', 'Startup')


def instalar():
    pythonw = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
    _apagar_atalho_antigo()
    atalho = os.path.join(_pasta_inicializar(), ATALHO)
    script = os.path.join(AQUI, 'painel.py')
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:ATALHO);"
          "$s.TargetPath=$env:ALVO;$s.Arguments=$env:ARGS;$s.WorkingDirectory=$env:PASTA;$s.Save()")
    env = dict(os.environ, ATALHO=atalho, ALVO=pythonw, ARGS=f'"{script}" --sem-navegador', PASTA=AQUI)
    subprocess.run(['powershell', '-NoProfile', '-Command', ps], env=env, check=True)
    _reativar_no_windows()
    if not _painel_ja_aberto():
        subprocess.Popen([pythonw, script, '--sem-navegador'], cwd=AQUI,
                         creationflags=getattr(subprocess, 'DETACHED_PROCESS', 0))
    print(f'Pronto: o painel liga junto com o Windows e já está rodando em http://127.0.0.1:{PORTA}')


def _reativar_no_windows():
    """Desativado em Configurações > Aplicativos > Inicialização, o atalho existe mas o Windows não o abre."""
    import winreg
    chave = r'Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder'
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, chave, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, ATALHO)
    except FileNotFoundError:
        pass


def _apagar_atalho_antigo():
    antigo = os.path.join(_pasta_inicializar(), ATALHO_ANTIGO)
    if os.path.exists(antigo):
        os.remove(antigo)


def desinstalar():
    _apagar_atalho_antigo()
    atalho = os.path.join(_pasta_inicializar(), ATALHO)
    if os.path.exists(atalho):
        os.remove(atalho)
    print('O painel não liga mais junto com o Windows.')


def main():
    if sys.stdout:  # pythonw não tem saída; redirecionada em cp1252, não tem os símbolos do progresso
        sys.stdout.reconfigure(errors='replace')
    if '--instalar' in sys.argv:
        return instalar()
    if '--desinstalar' in sys.argv:
        return desinstalar()
    url = f'http://127.0.0.1:{PORTA}/'
    if _painel_ja_aberto():
        if '--sem-navegador' not in sys.argv:
            webbrowser.open(url)
        return
    motor = Motor()
    motor.carregar_ultimo()
    try:
        srv = criar_servidor(motor)
    except OSError as e:
        loga(AQUI, 'ERROR', f'Painel não abriu a porta {PORTA}: {e}')
        print(f'A porta {PORTA} está ocupada por outro programa. Feche-o e abra o painel de novo.')
        return
    if motor.config['continuar']:  # o computador desligou no meio do download
        motor.rodar()
    if '--sem-navegador' not in sys.argv:
        print(f'Painel em {url}  (Ctrl+C para fechar)')
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        motor.pausar()


if __name__ == '__main__':
    main()
