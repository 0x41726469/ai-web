import { supabase } from './supabaseClient';
import type { Conversation, Message } from '../types/chat';

export async function fetchUserConversations(userId: string): Promise<Conversation[]> {
  const { data: convRows, error: convErr } = await supabase
    .from('conversations')
    .select('*')
    .eq('user_id', userId)
    .order('updated_at', { ascending: false });

  if (convErr || !convRows) {
    console.error('Gagal load conversations:', convErr);
    return [];
  }

  const convIds = convRows.map((c) => c.id);
  if (convIds.length === 0) return [];

  const { data: msgRows, error: msgErr } = await supabase
    .from('messages')
    .select('*')
    .in('conversation_id', convIds)
    .order('created_at', { ascending: true });

  if (msgErr) {
    console.error('Gagal load messages:', msgErr);
  }

  const messagesByConv = new Map<string, Message[]>();
  for (const row of msgRows || []) {
    const meta = (row.metadata || {}) as Record<string, any>;
    const msg: Message = {
      id: row.id,
      role: row.role,
      content: row.content,
      createdAt: Number(row.created_at),
      reasoning: meta.reasoning,
      routedModel: meta.routedModel,
      routedProvider: meta.routedProvider,
      routedNote: meta.routedNote,
      council: meta.council,
      isError: meta.isError,
      feedback: meta.feedback,
      attachments: meta.attachments,
    };
    const list = messagesByConv.get(row.conversation_id) || [];
    list.push(msg);
    messagesByConv.set(row.conversation_id, list);
  }

  return convRows.map((c) => ({
    id: c.id,
    title: c.title,
    modelId: c.model_id,
    createdAt: Number(c.created_at),
    updatedAt: Number(c.updated_at),
    messages: messagesByConv.get(c.id) || [],
  }));
}

export async function upsertConversation(userId: string, conv: Conversation) {
  const { error } = await supabase.from('conversations').upsert({
    id: conv.id,
    user_id: userId,
    title: conv.title,
    model_id: conv.modelId,
    created_at: conv.createdAt,
    updated_at: conv.updatedAt,
  });
  if (error) console.error('Gagal sync conversation:', error);
}

export async function upsertMessage(conversationId: string, msg: Message) {
  const cleanAttachments = msg.attachments?.map(({ base64Data, previewUrl, ...rest }) => rest);

  const { error } = await supabase.from('messages').upsert({
    id: msg.id,
    conversation_id: conversationId,
    role: msg.role,
    content: msg.content,
    created_at: msg.createdAt,
    metadata: {
      reasoning: msg.reasoning,
      routedModel: msg.routedModel,
      routedProvider: msg.routedProvider,
      routedNote: msg.routedNote,
      council: msg.council,
      isError: msg.isError,
      feedback: msg.feedback,
      attachments: cleanAttachments,
    },
  });
  if (error) console.error('Gagal sync message:', error);
}

export async function syncConversationWithMessages(userId: string, conv: Conversation) {
  await upsertConversation(userId, conv);
  for (const msg of conv.messages) {
    await upsertMessage(conv.id, msg);
  }
}

export async function deleteConversationFromDb(conversationId: string) {
  const { error } = await supabase.from('conversations').delete().eq('id', conversationId);
  if (error) console.error('Gagal hapus conversation:', error);
}

export async function clearAllUserConversationsFromDb(userId: string) {
  const { error } = await supabase.from('conversations').delete().eq('user_id', userId);
  if (error) console.error('Gagal hapus semua conversation:', error);
}
