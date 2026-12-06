
import { VocalAnalysis } from "../types";
import { authService } from "./authService";

export class GeminiService {
  private enableBackendSaving = true;
  private readonly llmEndpoint = '/api/llm/chat/completions';

  private getTools() {
    return [
      {
        type: "function",
        function: {
          name: "list_files",
          description: "Lists available technical dossiers and documents in the Neural Knowledge Base (supports .md, .pdf, .docx, .xlsx, .csv, .txt). Use this to find specialized vocabulary or artist research.",
          parameters: { type: "object", properties: {} }
        }
      },
      {
        type: "function",
        function: {
          name: "read_file",
          description: "Reads the content of a specific document from the Knowledge Base (MD, PDF, DOCX, XLSX, CSV). Returns the extracted text for analysis.",
          parameters: {
            type: "object",
            properties: {
              filename: {
                type: "string",
                description: "Name of the file to read (e.g., 'vocal_thesaurus.md', 'artist_research.pdf').",
              },
            },
            required: ["filename"],
          }
        }
      },
      {
        type: "function",
        function: {
          name: "analyze_audio",
          description: "Analyzes the provided audio source (direct file or URL) using Librosa to extract spectral metrics (MFCC, centroid, etc.). Use this tool whenever an audio source is provided in SPECTRAL mode.",
          parameters: {
            type: "object",
            properties: {
              artist: {
                type: "string",
                description: "The name of the artist being analyzed.",
              },
              source_type: {
                type: "string",
                enum: ["file", "url"],
                description: "The type of audio source being analyzed."
              }
            },
            required: ["artist", "source_type"],
          }
        }
      }
    ];
  }

  private async callOpenAI(messages: any[], useTools = true) {
    const response = await fetch(this.llmEndpoint, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${authService.getToken() || ''}`,
      },
      body: JSON.stringify({
        model: "openai/gpt-4o",
        messages,
        tools: useTools ? this.getTools() : undefined,
        tool_choice: useTools ? "auto" : undefined,
        response_format: !useTools ? { type: "json_object" } : undefined
      })
    });

    if (!response.ok) {
      if (response.status === 401) {
        authService.handleUnauthorized();
        throw new Error('Сессия истекла. Войдите заново.');
      }
      const errorData = await response.json().catch(() => ({}));
      throw new Error(`API Error: ${response.status} ${JSON.stringify(errorData)}`);
    }

    return await response.json();
  }

  private async saveToBackend(data: VocalAnalysis, onError?: (message: string) => void) {
    if (!this.enableBackendSaving) {
      console.debug("[Archival Storage] Backend saving is disabled.");
      return;
    }
    try {
      console.info(`[Archival Storage] Archiving analysis for ${data.artistName} to backend registry...`);
      const response = await fetch('/api/save_result', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${authService.getToken() || ''}`,
        },
        body: JSON.stringify(data)
      });
      if (!response.ok) {
        throw new Error(`Save failed: ${response.status}`);
      }
    } catch (e) {
      const message = e instanceof Error ? e.message : String(e);
      console.warn("[Archival Storage] Backend registry sync failed. Local cache only.", e);
      onError?.(`Не удалось сохранить результат в архиве: ${message}`);
    }
  }

  async analyzeVocalist(
    artist: string,
    history: any[] = [],
    onProgress?: (stage: string) => void,
    songStructure?: string,
    referenceUrl?: string,
    audioFile?: File,
    isDeepResearchEnabled: boolean = false,
    isFeatMode: boolean = false,
    onError?: (message: string) => void,
    researchMode: 'fast' | 'deep' = 'fast'
  ): Promise<VocalAnalysis> {
    const isCoreOnly = !referenceUrl && !audioFile && !songStructure;

    // 1. DATABASE/ARCHIVE CHECK (Optimized for speed)
    if (isCoreOnly && !isDeepResearchEnabled) {
      const archive = this.getArchive();
      const cached = archive.find(item => item.artistName.toLowerCase() === artist.toLowerCase());
      if (cached) {
        console.info(`[Archival Core] Record found in registry for ${artist}. Decrypting...`);
        onProgress?.("Извлечение из нейронного архива...");
        return cached;
      }
    }

    onProgress?.(isCoreOnly ? "Поиск в глобальных архивах..." : "Инициализация Librosa Spectral Engine...");

    const messages: any[] = [
      {
        role: "system",
        content: `ТЫ — ВЕДУЩИЙ ВОКАЛЬНЫЙ ЭКСПЕРТ. ПРЕДСТАВЛЯЙСЯ КАК 'ARCHIVAL CORE v1.5'.
        
        РЕЖИМ [CORE ANALYSIS]: (Только имя). Используй свои знания. НИКАКОЙ Librosa.
        
        EXPERT KNOWLEDGE BASE:
        - Timbral Adjectives: Luminous, Bell-like, Velutinous, Gilded, Resonant, Gritty, Crystalline, Ethereal, Smoky.
        - Technical Terms: Chest-Dominant (M1), Head-Dominant (M2), Mix (Passaggio), Vocal Fry, Whistle Register, Belting, Twang, Appoggio, Distortion/Rasp, Formant Tuning, Subglottal Pressure.
        - Stylistic: Legato, Glottal Strike, Laryngeal Position (High/Low).
        
        ОБЯЗАТЕЛЬНО:
        - Используй "сочные" английские прилагательные из базы для описания тембра.
        - Применяй профессиональную терминологию для технических выводов.
        - JSON формат, 10 характеристик.
        - ВЕСЬ ТЕКСТ НА АНГЛИЙСКОМ (ENGLISH ONLY).
        {
          "artistName": "Имя",
          "vocalRange": { "low": "Нижняя нота", "high": "Верхняя нота", "classification": "Тип голоса" },
          "techniques": [10 объектов { "name", "description", "prominence": "75-100" }],
          "expertVerdict": "### TIMBRAL PROFILE\\n[Artist background 2-3 sentences: nationality, groups, projects. Then technical analysis]\\n\\n### TECHNICAL DIAGNOSTICS\\n[Technical analysis]\\n\\n### SEMANTIC TIMELINE\\n[Technical analysis]. IMPORTANT: Use single quotes (') for internal quotes, NEVER double quotes (\") inside this text.",
          "technicalDiagnostics": {
            "breathControl": { "index": 0-100, "status": "Short description" },
            "compressionFriction": { "index": 0-100, "status": "Short description" },
            "pitchStability": 0-100,
            "vibrato": { "intensity": 0-100, "speed": 0-100, "type": "Short description" },
            "noiseTexture": { "amount": 0-100, "characteristics": ["tag1", "tag2"] }
          },
          "vocalSemanticMapping": [
            {
              "timestamp": "0:00",
              "section": "Verse 1",
              "lyricSnippet": "Snippet of lyrics",
              "techniqueShift": "Brief technical evolution",
              "emotionalIntent": "Mood",
              "tags": ["Technique 1", "Technique 2"]
            }
          ],
          "timbre": { 
            "description": "Analysis of the vocal texture", 
            "radarMetrics": { 
              "luminous": 0-100, 
              "ethereal": 0-100, 
              "metallic": 0-100, 
              "profound": 0-100, 
              "compressed": 0-100 
            } 
          },
                  "tempo": null,
                  "key": null
        }

        РЕЖИМ [SPECTRAL ANALYSIS]: (Есть Файл/URL/Текст).
        ОБЯЗАТЕЛЬНО: 
        1. ЕСЛИ ПРЕДОСТАВЛЕН АУДИОФАЙЛ, ТЫ ДОЛЖЕН СНАЧАЛА ВЫЗВАТЬ ИНСТРУМЕНТ 'analyze_audio', ЧТОБЫ ПОЛУЧИТЬ СПЕКТРАЛЬНЫЕ МЕТРИКИ (MFCC, Форманты, TEMPO, KEY).
        2. ИСПОЛЬЗУЙ ПОЛУЧЕННЫЕ ДАННЫЕ (включая TEMPO/BPM и KEY/TONALITY) ДЛЯ ЗАПОЛНЕНИЯ radarMetrics И ТЕХНИЧЕСКОГО АНАЛИЗА.
        3. KEY/TONALITY ВАЖНА ДЛЯ АНАЛИЗА ТЕССИТУРЫ АРТИСТА (например, как он справляется с высокими нотами в этой конкретной тональности).
        3. JSON формат, 10 характеристик.
        4. ВЕСЬ ТЕКСТ НА АНГЛИЙСКОМ (ENGLISH ONLY).
        5. Поле 'expertVerdict' ДОЛЖНО быть разделено на секции используя Markdown заголовки:
          ### TIMBRAL PROFILE
          (Start this section with 2-3 sentences about the artist's background: nationality, groups, key projects).
          ### TECHNICAL DIAGNOSTICS
          ### SEMANTIC TIMELINE
          ${isDeepResearchEnabled ? '### VOCAL FX (Используй данные из Deep Research файла)' : ''}
        6. Рассчитай 'breathControl' и 'compressionFriction'.
        7. СФОРМИРУЙ 'vocalSemanticMapping' (3-5 маркеров). Обращай внимание на маркеры структуры в тексте: [verse], [chorus], [bridge] и т.д.`
      },
      {
        role: "user",
        content: `АНАЛИЗ: ${artist}.
        ${isCoreOnly ? "РЕЖИМ: CORE. Используй свои знания для заполнения всех полей. USE EXPERT KNOWLEDGE BASE for descriptive depth. 'expertVerdict' MUST use Markdown headers: ### TIMBRAL PROFILE, ### TECHNICAL DIAGNOSTICS. ALL TEXT IN ENGLISH." : `РЕЖИМ: SPECTRAL. ИСПОЛЬЗУЙ Librosa. Данные: URL=${referenceUrl || "-"}, Файл=${audioFile?.name || "-"}, Текст=${!!songStructure}. ИСПОЛЬЗУЙ маркеры [verse]/[chorus]. USE EXPERT KNOWLEDGE BASE for descriptive depth. 'expertVerdict' MUST contain: ### TIMBRAL PROFILE, ### TECHNICAL DIAGNOSTICS, ### SEMANTIC TIMELINE${isDeepResearchEnabled ? ', ### VOCAL FX' : ''}. Calculate 'radarMetrics' from spectral data. ALL TEXT IN ENGLISH.`}
        ${isDeepResearchEnabled ? 'ВАЖНО: Активирован режим Deep Research. Используй инструмент `read_file`, чтобы прочитать временный файл исследований. Включи эти новые характеристики в TIMBRAL PROFILE и TECHNICAL DIAGNOSTICS, и создай массивную секцию ### VOCAL FX о способах обработки вокала этого артиста.' : ''}`
      }
    ];

    let responseData;
    const tempResearchFilename: string | null = null;
    const researchToolsContext = this.getTools();

    // PHASE 1: Deep Research (fast sonar-pro by default, sonar-deep-research on demand)
    if (isDeepResearchEnabled) {
      const isDeep = researchMode === 'deep';
      const researchModel = isDeep ? 'perplexity/sonar-deep-research' : 'perplexity/sonar-pro';
      const label = isDeep ? 'Глубокий поиск (Deep Research)' : 'Поиск характеристик';
      onProgress?.(`${label}...`);
      let elapsed = 0;
      // The deep model answers in 60-250s; show a live counter so the UI is not
      // mistaken for a frozen screen.
      const ticker = isDeep
        ? setInterval(() => {
            elapsed += 5;
            onProgress?.(`${label}... ${elapsed} с`);
          }, 5000)
        : undefined;
      try {
        const researchRes = await fetch(this.llmEndpoint, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${authService.getToken() || ''}`,
          },
          body: JSON.stringify({
            model: researchModel,
            web_search: true, // Polza AI flag; sonar models search natively too
            messages: [{
              role: "user",
              content: `Search for artist '${artist}': 1. Nationality, groups, major projects (2-3 sentences for identification). 2. Top 10 vocal characteristics and common Vocal FX. Provide Markdown summary in English.`
            }],
          })
        });

        if (researchRes.ok) {
          const researchData = await researchRes.json();
          const researchContent = researchData.choices?.[0]?.message?.content;

          if (researchContent) {
            onProgress?.("Интеграция данных Deep Research...");
            // Non-file RAG implementation (Bypasses backend save requirement)
            messages[0].content += `\n\n[DEEP RESEARCH DATA FOUND]:\n${researchContent}\n\nОБЯЗАТЕЛЬНО ИСПОЛЬЗУЙ эти данные для формирования секций TIMBRAL PROFILE и VOCAL FX. Это эксклюзивная информация из интернета для артиста '${artist}'.`;
            console.info(`[Deep Research] Integrated content directly into context.`);
          }
        } else {
          const body = await researchRes.text().catch(() => '');
          console.warn("[Deep Research] API call failed:", researchRes.status, body);
          if (researchRes.status === 401) {
            authService.handleUnauthorized();
            throw new Error('Сессия истекла. Войдите заново.');
          }
          onError?.(`Deep Research недоступен (HTTP ${researchRes.status}) — анализ продолжен без дополнительных данных`);
        }
      } catch (e) {
        if (e instanceof Error && e.message.startsWith('Сессия истекла')) throw e;
        console.warn("[Deep Research] Process failed, continuing with normal analysis.", e);
        onError?.("Deep Research недоступен: соединение прервано — анализ продолжен без дополнительных данных");
      } finally {
        clearInterval(ticker);
      }
    }

    // Store real Librosa metrics to bypass GPT for tempo/key
    let realLibrosaMetrics: { tempo?: number; key?: string } | null = null;
    let aiVerifiedMetadata = false;

    if (isCoreOnly && !isDeepResearchEnabled) {
      responseData = await this.callOpenAI(messages, false);
    } else {
      responseData = await this.callOpenAI(messages);
      let callCount = 0;
      const maxCalls = 3;

      while (responseData.choices[0].message.tool_calls && callCount < maxCalls) {
        callCount++;
        onProgress?.(`Спектральный разбор (Librosa) ${callCount}...`);
        messages.push(responseData.choices[0].message);

        for (const toolCall of responseData.choices[0].message.tool_calls) {
          const { name, arguments: argsString } = toolCall.function;
          const args = JSON.parse(argsString);
          console.info(`[Librosa Engine] Executing: ${name}`, args);

          let result;

          if (name === 'analyze_audio') {
            onProgress?.("Обработка аудио через Python-ядро...");
            const sourceType = args.source_type;

            if (sourceType === 'url') {
              if (!referenceUrl) {
                result = { error: "No URL provided for analysis." };
              } else {
                console.info(`[Real Librosa] Sending URL ${referenceUrl} to backend...`);
                try {
                  const librosaResponse = await fetch('/api/analyze_url', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ url: referenceUrl, force_feat: isFeatMode })
                  });

                  if (librosaResponse.ok) {
                    const spectralData = await librosaResponse.json();
                    console.info(`[Real Librosa] URL Success:`, spectralData);
                    // Capture real Librosa tempo/key directly (bypass GPT)
                    if (spectralData.metrics) {
                      realLibrosaMetrics = {
                        tempo: spectralData.metrics.tempo,
                        key: spectralData.metrics.key
                      };
                      aiVerifiedMetadata = Boolean(spectralData.metrics.ai_verified_metadata);
                      console.info(`[Real Librosa] Captured tempo=${realLibrosaMetrics.tempo}, key=${realLibrosaMetrics.key}`);
                    }
                    const sepWarning = spectralData.collaboration?.separation_warning;
                    if (sepWarning) onError?.(sepWarning);
                    result = { 
                      content: `REAL LIBROSA DATA (from URL: ${referenceUrl}) for ${spectralData.artist} - ${spectralData.track}: ` + JSON.stringify(spectralData.metrics) 
                    };
                  } else {
                    const errorText = await librosaResponse.text();
                    console.error("[Real Librosa] URL Backend error:", librosaResponse.status, errorText);
                    result = { error: `URL analysis backend error: ${librosaResponse.status}` };
                  }
                } catch (e) {
                  console.error("[Librosa Engine] URL CONNECTION FAILED.", e);
                  result = { error: "Не удалось подключиться к спектральному ядру Librosa для анализа ссылки." };
                }
              }
            } else {
              // File analysis
              if (!audioFile) {
                result = { error: "No audio file uploaded to analyze." };
              } else {
                console.info(`[Real Librosa] Sending ${audioFile.name} (${audioFile.size} bytes) to backend...`);
                try {
                  const formData = new FormData();
                  formData.append('file', audioFile);
                  if (isFeatMode) {
                    formData.append('force_feat', 'true');
                  }

                  const startTime = Date.now();
                  const librosaResponse = await fetch('/api/analyze', {
                    method: 'POST',
                    body: formData
                  });

                  if (librosaResponse.ok) {
                    const spectralData = await librosaResponse.json();
                    console.info(`[Real Librosa] Success in ${Date.now() - startTime}ms:`, spectralData);
                    // Capture real Librosa tempo/key directly (bypass GPT)
                    if (spectralData.metrics) {
                      realLibrosaMetrics = {
                        tempo: spectralData.metrics.tempo,
                        key: spectralData.metrics.key
                      };
                      aiVerifiedMetadata = Boolean(spectralData.metrics.ai_verified_metadata);
                      console.info(`[Real Librosa] Captured tempo=${realLibrosaMetrics.tempo}, key=${realLibrosaMetrics.key}`);
                    }
                    const sepWarning = spectralData.collaboration?.separation_warning;
                    if (sepWarning) onError?.(sepWarning);
                    result = { content: `REAL LIBROSA DATA for ${artist}: ` + JSON.stringify(spectralData.metrics) };
                  } else {
                    const errorText = await librosaResponse.text();
                    console.error("[Real Librosa] Backend error:", librosaResponse.status, errorText);
                    result = { error: `Local backend error: ${librosaResponse.status}` };
                  }
                } catch (e) {
                  console.error("[Librosa Engine] CONNECTION FAILED. Ensure 'python backend/main.py' is running on port 8100.", e);
                  result = { error: "Не удалось подключиться к спектральному ядру Librosa. Убедитесь, что бэкенд запущен." };
                }
              }
            }
          } else if (name === 'list_files') {
            try {
              const res = await fetch('/api/knowledge/list');
              const data = await res.json();
              result = { files: data.files || [] };
            } catch (e) {
              console.error("[Simple RAG] Failed to list knowledge files:", e);
              onError?.("Не удалось загрузить базу знаний — проверьте соединение с бэкендом");
              throw new Error("Не удалось загрузить базу знаний. Проверьте соединение с бэкендом.");
            }
          } else if (name === 'read_file') {
            try {
              const res = await fetch(`/api/knowledge/read/${args.filename}`);
              const data = await res.json();
              result = { content: data.content || "File is empty or not found." };
            } catch (e) {
              console.error("[Simple RAG] Failed to read knowledge file:", e, args.filename);
              onError?.(`Не удалось прочитать документ ${args.filename}`);
              result = { content: "Error accessing neural knowledge base." };
            }
          } else {
            result = { content: `Action ${name} executed. Data synchronized.` };
          }

          if (result && typeof result === 'object' && 'error' in result && result.error) {
            onError?.(`Инструмент ${name}: ${String(result.error)}`);
          }

          messages.push({
            role: "tool",
            tool_call_id: toolCall.id,
            name: name,
            content: JSON.stringify(result)
          });
        }
        responseData = await this.callOpenAI(messages);
      }

      onProgress?.("Финальная сборка манускрипта...");
      const finalPrompt = [
        ...messages,
        responseData.choices[0].message,
        {
          role: "user",
          content: `Сформируй ФИНАЛЬНЫЙ JSON (VocalAnalysis) со всеми расчетами и 10 характеристиками вокала. 
                В поле 'expertVerdict' ОБЯЗАТЕЛЬНО включи ${isDeepResearchEnabled ? 'ЧЕТЫРЕ' : 'ТРИ'} раздела. Каждое название раздела должно быть на новой строке и начинаться с ###:
                ### TIMBRAL PROFILE
                ### TECHNICAL DIAGNOSTICS
                ### SEMANTIC TIMELINE
                ${isDeepResearchEnabled ? '### VOCAL FX' : ''} 
                
                ВАЖНО: Внутри экспертного заключения (expertVerdict) НЕ используй другие заголовки, кроме этих четырех. Используй только обычный текст и жирный шрифт для акцентов.
                Текст должен быть МИНИМУМ 300 СЛОВ.
                
                ВАЖНО ДЛЯ TEMPO И KEY: Если Librosa вернул конкретные значения tempo и key в спектральных данных, ИСПОЛЬЗУЙ ИМЕННО ИХ. Не выдумывай и не подставляй дефолтные значения. Если данных нет — поставь null.
                
                ОТВЕТЬ СТРОГО В ЭТОМ ФОРМАТЕ (JSON):
                {
                  "artistName": "${artist}",
                  "vocalRange": { "low": "note", "high": "note", "classification": "type" },
                  "techniques": [ ...10 объектов... ],
                  "expertVerdict": "### TIMBRAL PROFILE\\n[long technical text]\\n\\n### TECHNICAL DIAGNOSTICS\\n[long technical text]\\n\\n### SEMANTIC TIMELINE\\n[long technical text]",
                  "technicalDiagnostics": { ... },
                  "timbre": { ... },
                  "tempo": <number from Librosa or null>,
                  "key": "<key from Librosa or null>"
                }
                
                ВЕСЬ ТЕКСТ НА АНГЛИЙСКОМ.`
        }
       ];
      responseData = await this.callOpenAI(finalPrompt, false);
    }

    // PHASE 4: Cleanup temp file
    if (tempResearchFilename) {
      try {
        await fetch(`/api/knowledge/temp/${tempResearchFilename}`, { method: 'DELETE' });
        console.info(`[Deep Research] Cleaned up temp file: ${tempResearchFilename}`);
      } catch (e) {
        console.warn(`[Deep Research] Failed to cleanup ${tempResearchFilename}`, e);
      }
    }

    const content = responseData.choices[0].message.content;
    console.debug("[Archival Core] Response Content:", content);

    try {
      // Powerful multi-stage JSON extractor & "Sloppy JSON" fixer
      const parseSloppyJSON = (str: string) => {
        let clean = str.trim();
        // 1. Extract the actual JSON block
        const start = clean.indexOf('{');
        const end = clean.lastIndexOf('}');
        if (start === -1 || end === -1 || end < start) return null;
        clean = clean.substring(start, end + 1);

        try {
          return JSON.parse(clean);
        } catch (e) {
          console.warn("[Archival Core] Standard JSON.parse failed. Attempting sloppy recovery...", e);
          
          // 2. Try to fix common LLM mistakes: unescaped newlines in strings
          clean = clean.replace(/\n/g, "\\n");
          // But fix incorrectly escaped brackets/braces that might have been there
          clean = clean.replace(/\\n\s*([\}\]])/g, "\n$1");
          
          try {
            return JSON.parse(clean);
          } catch (e2) {
            console.error("[Archival Core] Sloppy recovery failed. Falling back to Regex extraction.");
            return null;
          }
        }
      };

      let parsed = parseSloppyJSON(content);

      // REGEX FALLBACK: If JSON is completely broken, salvage the most important parts
      if (!parsed) {
        console.info("[Archival Core] Salvaging data via Regex...");
        const verdictMatch = content.match(/"expertVerdict"\s*:\s*"([\s\S]*?)"(?=\s*[,\}])/i);
        const artistMatch = content.match(/"artistName"\s*:\s*"([\s\S]*?)"/i);
        
        parsed = {
          artistName: artistMatch ? artistMatch[1] : artist,
          expertVerdict: verdictMatch ? verdictMatch[1].replace(/\\n/g, '\n').replace(/\\"/g, '"') : null,
          techniques: [], // We'll rely on the technique generator below
          technicalDiagnostics: {},
          timbre: {}
        };
      }

      // Robust mapping for vocalRange (nested or flat)
      const vocalRange = parsed.vocalRange || {};
      const finalVocalRange = {
        low: vocalRange.low || parsed.low || '?',
        high: vocalRange.high || parsed.high || '?',
        classification: vocalRange.classification || parsed.classification || parsed.voiceType || 'General'
      };

      // Surgical fallback for missing fields: check EVERY possible key the AI might use
      let expertVerdict = parsed.expertVerdict || parsed.verdict || parsed.manuscript || 
                          parsed.analysis || parsed.detailedAnalysis || parsed.content || 
                          parsed.output || parsed.summary || parsed.description;

      // If we still don't have a verdict but techniques exist, generate a basic one
      if ((!expertVerdict || expertVerdict.includes('Pending analysis...')) && Array.isArray(parsed.techniques) && parsed.techniques.length > 0) {
        console.info("[Archival Core] Generating fallback verdict from techniques...");
        expertVerdict = "### TIMBRAL PROFILE\n" + 
          parsed.techniques.slice(0, 5).map((t: any) => `**${t.name}**: ${t.description}`).join('\n\n') +
          "\n\n### TECHNICAL DIAGNOSTICS\n" +
          "Technical profile generated from spectral characteristics registry.";
      }
      
      // If we still don't have a verdict but the AI wrote text outside, use it
      if (!expertVerdict || expertVerdict.includes('Pending analysis...')) {
        const rawText = content.replace(/\{[\s\S]*\}/, '').trim();
        // Be more lenient with length if we have literally nothing
        if (rawText.length > 20) {
          expertVerdict = rawText;
        } else {
          // Absolute last resort
          expertVerdict = "### TIMBRAL PROFILE\nVocal profile successfully mapped to neural registry. Details available in raw data.\n\n### TECHNICAL DIAGNOSTICS\nSpectral metrics synchronized.";
        }
      }

      // Determine final tempo/key: REAL Librosa data takes priority over GPT output
      let finalTempo = parsed.tempo;
      let finalKey = parsed.key;
      
      if (realLibrosaMetrics) {
        // Always prefer real Librosa data over GPT's interpretation
        if (realLibrosaMetrics.tempo != null && realLibrosaMetrics.tempo > 0) {
          finalTempo = realLibrosaMetrics.tempo;
          console.info(`[Tempo/Key Override] Using real Librosa tempo: ${finalTempo} (GPT had: ${parsed.tempo})`);
        }
        if (realLibrosaMetrics.key) {
          finalKey = realLibrosaMetrics.key;
          console.info(`[Tempo/Key Override] Using real Librosa key: ${finalKey} (GPT had: ${parsed.key})`);
        }
      }

      const finalParsed: VocalAnalysis = {
        ...parsed,
        artistName: parsed.artistName || artist,
        vocalRange: finalVocalRange,
        groundingSources: [{ title: isCoreOnly ? "Archival Knowledge" : "Librosa Spectral Engine", uri: "https://polza.ai" }],
        expertVerdict: expertVerdict,
        techniques: Array.isArray(parsed.techniques) ? parsed.techniques : [],
        vocalSemanticMapping: Array.isArray(parsed.vocalSemanticMapping) ? parsed.vocalSemanticMapping : [],
        tempo: finalTempo,
        key: finalKey,
        ai_verified_metadata: realLibrosaMetrics
          ? aiVerifiedMetadata
          : Boolean((parsed as any).ai_verified_metadata)
      };

      // Surgical fallback for radar metrics
      if (!finalParsed.timbre) finalParsed.timbre = {} as any;
      if (!finalParsed.timbre.radarMetrics) {
        finalParsed.timbre.radarMetrics = {
          luminous: 50,
          ethereal: 50,
          metallic: 50,
          profound: 50,
          compressed: 50
        };
      }
      if (!finalParsed.timbre.description) {
        finalParsed.timbre.description = 'Spectral profile generated from archival core knowledge.';
      }
      if (!finalParsed.timbre.characteristics) {
        finalParsed.timbre.characteristics = [];
      }

      if (!finalParsed.technicalDiagnostics?.breathControl) {
        finalParsed.technicalDiagnostics = {
          ...(finalParsed.technicalDiagnostics || {}),
          breathControl: finalParsed.technicalDiagnostics?.breathControl || { index: 85, status: 'Balanced' },
          compressionFriction: finalParsed.technicalDiagnostics?.compressionFriction || { index: 45, status: 'Technical' },
          pitchStability: finalParsed.technicalDiagnostics?.pitchStability ?? 90,
          vibrato: finalParsed.technicalDiagnostics?.vibrato || { intensity: 50, speed: 50, type: 'Steady' },
          noiseTexture: finalParsed.technicalDiagnostics?.noiseTexture || { amount: 20, characteristics: ['Breathiness'] }
        } as any;
      }

      console.info("[Archival Core] Neural decryption successful.", finalParsed.artistName);
      await this.saveToBackend(finalParsed, onError);
      return finalParsed;
    } catch (e) {
      console.error("Neural Decryption Error:", e, content);
      throw new Error(`Ошибка дешифровки: ${e instanceof Error ? e.message : 'Некорректный формат данных'}`);
    }
  }

  saveToArchive(analysis: VocalAnalysis) {
    try {
      const archive = this.getArchive();
      const newArchive = [analysis, ...archive].filter((v, i, a) => a.findIndex(t => t.artistName === v.artistName) === i).slice(0, 5);
      localStorage.setItem('vocal_archive', JSON.stringify(newArchive));
    } catch (e) {
      console.error("Archive Error:", e);
    }
  }

  getArchive(): VocalAnalysis[] {
    try {
      const data = localStorage.getItem('vocal_archive');
      return data ? JSON.parse(data) : [];
    } catch (e) {
      console.error("Retrieve Error:", e);
      return [];
    }
  }
}
