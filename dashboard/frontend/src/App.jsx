import { useEffect, useState } from "react";
import EntranceRoom from "./EntranceRoom.jsx";
import ConversationRoom from "./ConversationRoom.jsx";
import { useChat } from "./useChat.js";
import { useSettings } from "./useSettings.js";
import { getHealth } from "./api.js";

export default function App() {
  const [view, setView] = useState("entrance"); // entrance | room
  const [settings, update] = useSettings();
  const chat = useChat();
  const [health, setHealth] = useState(null);

  useEffect(() => { getHealth().then(setHealth).catch(() => setHealth({ agent: "offline", database: false })); }, []);

  const reduce = settings.reduceMotion || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

  return view === "entrance" ? (
    <EntranceRoom key="entrance" sound={settings.sound} reduceMotion={reduce} onEnter={() => setView("room")} />
  ) : (
    <ConversationRoom key="room" chat={chat} settings={settings} update={update} health={health} onBack={() => setView("entrance")} />
  );
}
