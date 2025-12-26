"use client";

import { useEffect, useState, useRef } from "react";

type Message = {
  client_id: number;
  message: string;
  server_id: string;
};

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [status, setStatus] = useState("Disconnected");
  const [input, setInput] = useState("");
  const [roomId, setRoomId] = useState("");
  const [activeRoom, setActiveRoom] = useState<string | null>(null);
  const [clientId, setClientId] = useState<number | null>(null);
  const [userCount, setUserCount] = useState<number>(0);
  const socketRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    // Generate a random client ID once on mount
    const id = Math.floor(Math.random() * 1000);
    setClientId(id);
  }, []);

  useEffect(() => {
    let interval: NodeJS.Timeout;
    if (activeRoom) {
      const fetchStats = async () => {
        try {
          // In dev, Next.js handles proxy, but here we hit nginx directly if running via npm run dev separately usually 
          // we need to know where backend is. 
          // Assuming localhost:8080 forwards /rooms/... to backend if we configured Nginx logic correctly?
          // Wait, our Nginx config only proxies / (root). We might need to update Nginx or make a direct call.
          // Let's assume Nginx forwards everything for now or update Nginx.
          // Actually, let's update Nginx configuration to be safe in the next step.
          const res = await fetch(`http://localhost:8080/rooms/${activeRoom}/stats`);
          const data = await res.json();
          setUserCount(data.user_count);
        } catch (e) {
          console.error("Failed to fetch stats", e);
        }
      };

      fetchStats();
      interval = setInterval(fetchStats, 5000);
    }
    return () => clearInterval(interval);
  }, [activeRoom]);

  const connectToRoom = (e: React.FormEvent) => {
    e.preventDefault();
    if (!roomId.trim() || !clientId) return;

    if (socketRef.current) {
      socketRef.current.close();
    }

    const ws = new WebSocket(`ws://localhost:8080/ws/${roomId}/${clientId}`);

    ws.onopen = () => {
      setStatus("Connected");
      setActiveRoom(roomId);
      setMessages([]); // Clear messages when switching rooms
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        setMessages((prev) => [...prev, data]);
      } catch (e) {
        console.error("Error parsing message", e);
      }
    };

    ws.onclose = () => {
      setStatus("Disconnected");
    };

    socketRef.current = ws;
  };

  const sendMessage = (e: React.FormEvent) => {
    e.preventDefault();
    if (socketRef.current && input.trim()) {
      socketRef.current.send(input);
      setInput("");
    }
  };

  return (
    <div className="min-h-screen bg-gray-900 text-white p-8 font-sans">
      <div className="max-w-2xl mx-auto">
        <header className="mb-8 border-b border-gray-700 pb-4">
          <h1 className="text-3xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-blue-400 to-purple-500">
            Distributed Socket Chat
          </h1>
          <div className="mt-2 flex items-center justify-between text-sm text-gray-400">
            <p>
              Client ID: <span className="text-blue-400 font-mono">{clientId}</span>
            </p>
            <p>
              Status:
              <span className={`ml-2 font-semibold ${status === "Connected" ? "text-green-400" : "text-red-400"}`}>
                {status} {activeRoom && `(Room: ${activeRoom} • ${userCount} Online)`}
              </span>
            </p>
          </div>
        </header>

        {/* Room Selection */}
        <div className="mb-6 bg-gray-800 p-4 rounded-lg border border-gray-700">
          <form onSubmit={connectToRoom} className="flex gap-2">
            <input
              type="text"
              className="flex-1 bg-gray-900 border border-gray-600 rounded-lg px-4 py-2 focus:outline-none focus:border-blue-500 text-sm"
              placeholder="Enter Room ID (e.g. 'general')"
              value={roomId}
              onChange={(e) => setRoomId(e.target.value)}
            />
            <button
              type="submit"
              className="bg-purple-600 hover:bg-purple-700 px-4 py-2 rounded-lg font-semibold text-sm transition-colors"
            >
              {activeRoom ? "Switch Room" : "Join Room"}
            </button>
          </form>
        </div>

        {activeRoom && (
          <>
            <div className="bg-gray-800 rounded-lg p-4 h-[60vh] overflow-y-auto mb-4 space-y-3 border border-gray-700 shadow-xl">
              {messages.length === 0 && (
                <p className="text-center text-gray-500 mt-10">No messages in {activeRoom} yet...</p>
              )}
              {messages.map((msg, idx) => (
                <div
                  key={idx}
                  className={`p-3 rounded-lg max-w-[80%] ${msg.client_id === clientId
                    ? "bg-blue-600 ml-auto"
                    : "bg-gray-700 mr-auto"
                    }`}
                >
                  <div className="text-xs text-blue-200 mb-1 flex justify-between gap-4">
                    <span>Client {msg.client_id}</span>
                    <span className="opacity-75">via {msg.server_id}</span>
                  </div>
                  <p className="text-white break-words">{msg.message}</p>
                </div>
              ))}
            </div>

            <form onSubmit={sendMessage} className="flex gap-2">
              <input
                type="text"
                className="flex-1 bg-gray-800 border border-gray-700 rounded-lg px-4 py-3 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-all"
                placeholder={`Message ${activeRoom}...`}
                value={input}
                onChange={(e) => setInput(e.target.value)}
              />
              <button
                type="submit"
                disabled={status !== "Connected"}
                className="bg-blue-600 hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed px-6 py-3 rounded-lg font-semibold transition-colors"
              >
                Send
              </button>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
