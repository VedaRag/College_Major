# VedaRAG — Ayurvedic Research & RAG Intelligence Platform

<p align="center">
  <strong>Grounded Ayurvedic Intelligence & Literature Retrieval</strong><br>
  Built with Tauri v2, React 19, TypeScript, Vite, and CRAG Pipeline Diagnostics.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Tauri-v2-24C8DB?logo=tauri&logoColor=white" alt="Tauri v2" />
  <img src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black" alt="React 19" />
  <img src="https://img.shields.io/badge/TypeScript-5.8-3178C6?logo=typescript&logoColor=white" alt="TypeScript" />
  <img src="https://img.shields.io/badge/Vite-7.0-646CFF?logo=vite&logoColor=white" alt="Vite" />
  <img src="https://img.shields.io/badge/Docker-Ready-2496ED?logo=docker&logoColor=white" alt="Docker" />
  <img src="https://img.shields.io/badge/Platforms-macOS%20|%20Windows%20|%20Linux%20|%20Android%20|%20Web-orange" alt="Multi-Platform" />
</p>

---

## ✦ Table of Contents

- [Overview](#overview)
- [Key Features](#key-features)
- [Project Architecture](#project-architecture)
- [Quick Start](#quick-start)
  - [Prerequisites](#prerequisites)
  - [Local Development](#local-development)
- [Docker Deployment (Host as Website)](#docker-deployment-host-as-website)
  - [Using Docker CLI](#using-docker-cli)
  - [Using Docker Compose](#using-docker-compose)
  - [Sharing via WhatsApp (.tar.gz image)](#sharing-via-whatsapp-targz-image)
- [Building Executables (Multi-Platform Release)](#building-executables-multi-platform-release)
  - [Automated GitHub Releases (CI/CD)](#automated-github-releases-cicd)
  - [Local Native Builds (macOS, Windows, Linux, Android)](#local-native-builds)
- [Backend & Supabase Configuration](#backend--supabase-configuration)
  - [Configuring the RAG API](#configuring-the-rag-api)
  - [Applying Supabase Migrations](#applying-supabase-migrations)
- [License](#license)

---

## ✦ Overview

**VedaRAG** is an academic research platform designed for Ayurvedic pharmaceutics, novel drug delivery systems, and classical Sanskrit medical literature. It connects to a high-performance Corrective RAG (CRAG) retrieval engine with cross-encoder reranking, BM25 lexical search, dense embeddings, and hallucination abstention.

The client is cross-platform, capable of running as:
1. **A Native Desktop App** on macOS (`.dmg`), Windows (`.msi` / `.exe`), and Linux (`.deb` / `.AppImage`).
2. **A Mobile App** on Android (`.apk`).
3. **A Hosted Web Application** via Docker / Nginx.

---

## ✦ Key Features

- **Command Palette & Search (⌘K / Ctrl+K):** Instant fuzzy search through past conversations, message contents, and sample research queries with keyboard shortcuts.
- **CRAG Diagnostic Tracing:** Real-time visibility into pipeline stages (query expansion, dense vector + BM25 fusion, cross-encoder reranker scores, noise filtering, and latency ms).
- **Dual Storage Engine:** Works 100% offline with fast local storage, with optional two-way sync to a remote Supabase PostgreSQL database.
- **Accurate Conversational Turn Tracking:** Counts cohesive research query-response pairs as unified message turns.
- **Aesthetic Tala-Patra Design:** Carefully crafted Palm-Leaf Parchment (Light) and Nocturnal Rasashastra (Midnight Dark) design themes.
- **Export Transcripts:** One-click Markdown export of entire research sessions with source citations and retrieval timings.

---

## ✦ Project Architecture

```
VedaRag/
├── .github/
│   └── workflows/
│       └── release.yml          # GitHub Actions multi-platform release pipeline
├── frontend/
│   ├── src-tauri/               # Tauri v2 native desktop & mobile Rust core
│   │   ├── src/                 # Rust entry points (main.rs, lib.rs)
│   │   ├── capabilities/        # Tauri v2 window security & ACL manifests
│   │   ├── icons/               # App icons for macOS, Windows, Linux
│   │   ├── Cargo.toml           # Rust dependencies (tauri v2, serde, plugins)
│   │   └── tauri.conf.json      # App window & bundle configuration
│   ├── src/
│   │   ├── components/          # ChatWindow, Sidebar, PromptInput, AccountMenu
│   │   ├── context/             # AppContext (global state, chat session management)
│   │   ├── pages/               # HomePage, LoginPage, RegisterPage
│   │   ├── services/            # chatService (API client, Supabase, cache)
│   │   ├── styles/              # Tala-Patra design tokens & typography
│   │   ├── config.ts            # Centralized API endpoint configuration
│   │   └── types.ts             # TypeScript definitions
│   ├── .env.example             # Environment template
│   ├── package.json             # Scripts & npm dependencies
│   └── vite.config.ts           # Tauri-optimized Vite configuration
├── migrations/                  # Complete Supabase PostgreSQL SQL schemas
│   ├── 00_full_schema.sql       # Consolidated complete schema
│   ├── 01_create_profiles.sql   # User scholar profiles
│   ├── 02_create_conversations.sql
│   ├── 03_create_messages.sql
│   ├── 04_create_message_citations.sql
│   └── README.md
├── Dockerfile                   # Multi-stage production web container
├── docker-compose.yml           # One-command Docker Compose stack
├── nginx.conf                   # High-performance Nginx SPA server config
├── .dockerignore                # Exclusions for clean container builds
└── .gitignore                   # Git ignore rules (logs, targets, envs)
```

---

## ✦ Quick Start

### Prerequisites

- **Node.js** 20+ & **pnpm** (`npm install -g pnpm`)
- **Rust** (stable): Required only for native desktop/mobile builds ([install via rustup](https://rustup.rs/))
- **Docker** (optional): For containerized web hosting

### Local Development

1. **Clone the repository:**
   ```bash
   git clone https://github.com/PrecognitionYash/College_Major.git
   cd College_Major
   ```

2. **Configure environment:**
   ```bash
   cp frontend/.env.example frontend/.env
   ```
   *(Update `VITE_API_BASE_URL` with your RAG backend server URL, e.g. `http://localhost:8000`)*

3. **Install dependencies:**
   ```bash
   cd frontend
   pnpm install
   ```

4. **Run Web Mode (Browser):**
   ```bash
   pnpm dev
   ```
   Open `http://localhost:1420` in your browser.

5. **Run Desktop Mode (Tauri Window):**
   ```bash
   pnpm tauri dev
   ```

---

## ✦ Docker Deployment (Host as Website)

Host the VedaRAG web application in an isolated, production-grade container.

### Using Docker CLI

```bash
# 1. Build the Docker image
docker build -t vedarag-web .

# 2. Run the container
docker run -d -p 3000:80 --name vedarag-web vedarag-web
```
Access the application at **`http://localhost:3000`**.

### Using Docker Compose

```bash
docker compose up -d
```

### Sharing via WhatsApp (`.tar.gz` image)

You can share a ready-to-run Docker image with colleagues over WhatsApp without sharing source code:

1. **Build and package the image on your computer:**
   ```bash
   docker build -t vedarag-web .
   docker save vedarag-web | gzip > vedarag-web.tar.gz
   ```
2. **Send `vedarag-web.tar.gz` over WhatsApp** as a Document.
3. **On the recipient's computer, they run:**
   ```bash
   docker load < vedarag-web.tar.gz
   docker run -d -p 3000:80 --name vedarag-web vedarag-web
   ```
   They can now open `http://localhost:3000`.

---

## ✦ Building Executables (Multi-Platform Release)

### Automated GitHub Releases (CI/CD)

The repository includes a ready-to-use GitHub Actions workflow [`.github/workflows/release.yml`](.github/workflows/release.yml) that builds release binaries for **macOS, Windows, Linux, and Android** automatically.

To create a new release:
```bash
git tag v0.1.0
git push origin v0.1.0
```
GitHub Actions will run parallel build jobs and attach the following installers directly to your GitHub Releases:
- **macOS:** `VedaRAG.dmg` (Universal binary for Apple Silicon & Intel)
- **Windows:** `VedaRAG.msi` and `VedaRAG.exe`
- **Linux:** `VedaRAG.deb` and `VedaRAG.AppImage`
- **Android:** `VedaRAG.apk`

---

### Local Native Builds

You can also build executables on your local workstation:

#### macOS Desktop
```bash
cd frontend
pnpm tauri build
# Output: src-tauri/target/release/bundle/dmg/VedaRAG_0.1.0_universal.dmg
```

#### Windows Desktop (Run on a Windows PC)
```bash
cd frontend
pnpm tauri build
# Output: src-tauri/target/release/bundle/msi/VedaRAG_0.1.0_x64_en-US.msi
```

#### Linux Desktop (Debian / Ubuntu)
```bash
# Install Linux GUI build dependencies
sudo apt-get install -y libwebkit2gtk-4.1-dev libappindicator3-dev librsvg2-dev patchelf
cd frontend
pnpm tauri build
# Output: src-tauri/target/release/bundle/deb/
```

#### Android Mobile (`.apk`)
```bash
cd frontend
# 1. Initialize Android project
pnpm tauri:android:init

# 2. Build Release APK
pnpm tauri:android:build
# Output: src-tauri/gen/android/app/build/outputs/apk/universal/release/app-universal-release-unsigned.apk
```

---

## ✦ Backend & Supabase Configuration

### Configuring the RAG API

In [`frontend/.env`](frontend/.env.example):
```dotenv
# Point to your running RAG backend server
VITE_API_BASE_URL=http://your-backend-ip:8000
```
The client expects the following standard endpoints:
- `POST /api/chat` or `POST /api/chat/stream`: Streamed/synchronous RAG generation.
- `GET /health`: Health and latency check.
- `GET /api/pipeline/stages`: Registered pipeline stage metadata.

### Applying Supabase Migrations

If you choose to sync research conversations with a Supabase PostgreSQL instance:
1. Provide your credentials in `frontend/.env`:
   ```dotenv
   VITE_SUPABASE_URL=https://your-project.supabase.co
   VITE_SUPABASE_ANON_KEY=your-anon-public-key
   ```
2. Open the Supabase SQL Editor and execute [`migrations/00_full_schema.sql`](migrations/00_full_schema.sql). This sets up:
   - Row Level Security (RLS) policies
   - Tables: `profiles`, `conversations`, `messages`, `message_citations`, `message_feedback`, and `user_settings`.

---

## ✦ Clean Git Repository Checklist

Before pushing to your GitHub remote, verify your working tree:
```bash
git status
```
All build artifacts (`target/`, `dist/`, `node_modules/`, `.DS_Store`, local `.env`) are properly ignored by [`.gitignore`](.gitignore).

---

## ✦ License

Developed for the VedaRAG Ayurvedic Research Project. All rights reserved.
