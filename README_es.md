<div align="center">
  <img src="https://capsule-render.vercel.app/api?type=cylinder&color=gradient&customColorList=1,2&height=180&section=header&text=EpisodAI%20MCP&fontSize=75&fontAlignY=45&animation=scaleIn&fontColor=ffffff&desc=Aceleración%20AMX%20Apple%20Silicon%20%7C%20100%25%20Local%20%7C%20Memoria%20para%20Agentes%20de%20IA&descAlignY=65&descAlign=62" width="100%"/>

  <br>

  [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](https://opensource.org/licenses/MIT)
  [![English README](https://img.shields.io/badge/English-README-blue?style=for-the-badge)](README.md)
  [![Documentación en Español](https://img.shields.io/badge/Docs-Espa%C3%B1ol-orange?style=for-the-badge)](README_es.md)
[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-lalithbuilds-episodai-7ffaf3b5/badge.svg)](https://www.tensorblock.co/mcp/servers/github-lalithbuilds-episodai-7ffaf3b5)

</div>

<br>

> ⚡ **Acerca del Proyecto y Autor**  
> **Episodai** fue creado y es mantenido por **[Lalith Alpuri (@lalithbuilds)](https://github.com/lalithbuilds)**, también escrito **Alpuri Lalith** en el orden apellido-nombre.
> Es un servidor MCP (Model Context Protocol) local y soberano con aceleración por hardware en Apple Silicon para Claude Desktop, Cursor, Windsurf y Cline.

---

## ⚡ Características Principales
1. **Aceleración Hardware AMX en Apple Silicon:** Integración directa con `Accelerate.framework` (C-BLAS en macOS), con búsqueda p50 de 5.93 ms @ 1k / 18.68 ms @ 10k / 74.40 ms @ 50k y recall@5 del 100 % (BENCHMARKS.md).
2. **100% Local (Cero Egresos a la Nube):** Sus archivos de código y memoria residen exclusivamente en su archivo local SQLite WAL. Privacidad absoluta y cero fugas de datos.
3. **Búsqueda Híbrida 4-Way RRF:** Fusión de vectores densos, búsqueda léxica FTS5 (BM25), grafos de conocimiento recursivos y decaimiento cognitivo ACT-R.
4. **Sincronización con Bóvedas de Obsidian:** Conversión nativa de notas Markdown y enlaces `[[wikilinks]]` en grafos de conocimiento dinámicos.

---

## 🚀 Inicio Rápido (Sin Instalación previa vía `uvx`)

Configuración en Cursor (`~/.cursor/mcp.json`) o Claude Desktop (`claude_desktop_config.json`):
```json
{
  "mcpServers": {
    "episoda": {
      "command": "uvx",
      "args": ["episodai"]
    }
  }
}
```

---

## 📜 Licencia
Licencia MIT · Diseñado por [Lalith Alpuri](https://github.com/lalithbuilds).
