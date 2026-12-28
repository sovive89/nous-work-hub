export interface VoiceMessage {
  id: string;
  sessionId: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
}
export interface ConversationRequest {
  sessionId: string;
  message: VoiceMessage;
  model?: string;
}
export interface ConversationTransport {
  send(request: ConversationRequest, signal?: AbortSignal): Promise<VoiceMessage>;
}
export class CoreTransport implements ConversationTransport {
  constructor(private endpoint: string, private token: () => Promise<string>) {}
  async send(request: ConversationRequest, signal?: AbortSignal): Promise<VoiceMessage> {
    if (!this.endpoint) throw new Error("NØUS Core não configurado");
    const response = await fetch(this.endpoint, {
      method: "POST", signal,
      headers: {"Content-Type": "application/json", Authorization: "Bearer " + await this.token()},
      body: JSON.stringify(request)
    });
    if (!response.ok) throw new Error("Core HTTP " + response.status);
    const value = await response.json();
    if (!value || value.sessionId !== request.sessionId || value.role !== "assistant" ||
        typeof value.content !== "string" || typeof value.id !== "string" ||
        typeof value.createdAt !== "string") throw new Error("Resposta inválida do Core");
    return value;
  }
}
