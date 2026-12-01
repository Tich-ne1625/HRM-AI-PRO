"use client";

import { createContext, useContext, useRef, useState, type ReactNode } from "react";
import { useAuth } from "../auth/auth-provider";
import { WorkspaceDialog } from "../workspace/dialog";
import type { Anchor } from "./api";
import { CoachingPanel } from "./panel";

type Host = {open: (anchor: Anchor, trigger: HTMLButtonElement) => void};
const Context = createContext<Host | null>(null);
export const exclusivePanelEvent = "insighthr-exclusive-panel";
function exclusive() { return window.dispatchEvent(new Event(exclusivePanelEvent, {cancelable: true})); }

export function CoachingHost({children, dirty}: {children: ReactNode; dirty: (v: boolean, source?: string) => void}) {
  const [anchor, setAnchor] = useState<Anchor | null>(null), [active, setActive] = useState(false);
  const [warning, setWarning] = useState(false);
  const trigger = useRef<HTMLButtonElement | null>(null), panel = useRef<HTMLDivElement>(null);
  const back = () => {setActive(false); requestAnimationFrame(() => trigger.current?.focus());};
  return <Context.Provider value={{open: (next, button) => {
    if (!exclusive()) {setWarning(true); return;}
    setWarning(false); trigger.current = button;
    setAnchor(next); setActive(true);
    requestAnimationFrame(() => panel.current?.querySelector<HTMLButtonElement>("button")?.focus());
  }}}>
    {warning && <p role="status">Chat đang có bản nháp. Hãy gửi hoặc chủ động đóng chat trước khi mở cố vấn.</p>}
    <div hidden={active}>{children}</div>
    <div hidden={!active} ref={panel}>{anchor && <CoachingPanel key={`${anchor.kind}:${anchor.id}`} anchor={anchor} back={back} dirty={(v) => dirty(v, "coaching")} />}</div>
  </Context.Provider>;
}

export function CoachingButton({anchor}: {anchor: Anchor}) {
  const host = useContext(Context), {user} = useAuth();
  const [open, setOpen] = useState(false), [dirty, setDirty] = useState(false), [discard, setDiscard] = useState(false), [warning, setWarning] = useState(false);
  if (!user || user.role === "ADMIN" || (user.role === "HR") !== (anchor.kind === "CYCLE")) return null;
  const close = () => {if (dirty) setDiscard(true); else setOpen(false);};
  return <><button type="button" className="secondary coaching-trigger" onClick={(e) => {
    if (host) host.open(anchor, e.currentTarget);
    else if (exclusive()) {setWarning(false); setOpen(true);} else setWarning(true);
  }}>Trao đổi với cố vấn AI</button>{warning && <p role="status">Chat đang có bản nháp. Hãy gửi hoặc chủ động đóng chat trước.</p>}
    {open && <WorkspaceDialog title="Cố vấn theo ngữ cảnh" variant="content" close={close}>
      {discard && <div className="confirmation" role="alert"><p>Bạn có bản nhập chưa gửi.</p><button onClick={() => {setOpen(false); setDirty(false); setDiscard(false);}}>Bỏ bản nhập và đóng</button><button className="secondary" onClick={() => setDiscard(false)}>Tiếp tục soạn</button></div>}
      <CoachingPanel anchor={anchor} back={close} dirty={setDirty} />
    </WorkspaceDialog>}
  </>;
}
