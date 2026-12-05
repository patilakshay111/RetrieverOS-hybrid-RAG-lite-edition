import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import AccountPage from "./AccountPage";
import type { WorkspaceRequest } from "../../workspaces/WorkspaceProvider";

const SETTINGS = {
  chat: { provider: "opencode", model: "deepseek-v4.1-flash", base_url: "https://opencode.ai/inference/go/openai/v1", has_key: false },
  embeddings: { provider: "opencode", model: "text-embedding-3-small", base_url: "https://opencode.ai/inference/go/openai/v1", has_key: false },
  providers: {
    openai: { label: "OpenAI", key_hint: "sk-...", key_url: "https://platform.openai.com/api-keys", default_chat_model: "gpt-4o-mini", default_embedding_model: "text-embedding-3-small", default_chat_base_url: null, default_embedding_base_url: null, supports_chat: true, supports_embeddings: true },
    opencode: { label: "OpenCode Go", key_hint: "oc_sk-...", key_url: "https://opencode.ai/console", default_chat_model: "deepseek-v4.1-flash", default_embedding_model: "text-embedding-3-small", default_chat_base_url: "https://opencode.ai/inference/go/openai/v1", default_embedding_base_url: "https://opencode.ai/inference/go/openai/v1", supports_chat: true, supports_embeddings: true },
  },
};

function createRequest(): ReturnType<typeof vi.fn> & WorkspaceRequest {
  return vi.fn(async <T,>(path: string): Promise<T> => {
    if (path === "/v1/settings/llm") return structuredClone(SETTINGS) as T;
    return undefined as T;
  }) as ReturnType<typeof vi.fn> & WorkspaceRequest;
}

describe("AccountPage", () => {
  it("saves provider keys without displaying them after submission", async () => {
    const request = createRequest();
    render(<AccountPage request={request} />);

    await screen.findByText("Talking model");
    fireEvent.change(screen.getByLabelText("Chat API key"), {
      target: { value: "oc_sk-test-chat-key" },
    });
    fireEvent.change(screen.getByLabelText("Embedding API key"), {
      target: { value: "oc_sk-test-embedding-key" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save providers" }));

    expect(await screen.findByText("Provider settings saved. New questions use them immediately.")).toBeInTheDocument();
    expect(screen.queryByDisplayValue("oc_sk-test-chat-key")).not.toBeInTheDocument();
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        "/v1/settings/llm",
        expect.objectContaining({ method: "PUT" }),
      ),
    );
  });
});
