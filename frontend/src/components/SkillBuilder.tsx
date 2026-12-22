/**
 * Skill Builder - Visual Flow Editor for ULTRON Skills
 * Drag-and-drop node-based editor for creating custom skills
 */

import React, { useState, useCallback, useRef, useEffect } from 'react';
import { Plus, X, Trash2, Save, Download, Upload, ArrowRight, Zap, MessageSquare, Code, Database, Globe, Settings, ChevronDown } from 'lucide-react';

// Icon name to component mapping
const ICON_MAP: Record<string, React.ComponentType<{ size?: number; style?: React.CSSProperties }>> = {
  Plus, X, Trash2, Save, Download, Upload, ArrowRight, Zap, MessageSquare, Code, Database, Globe, Settings, ChevronDown,
};

function getIcon(name: string) {
  return ICON_MAP[name] || MessageSquare;
}

export interface SkillNode {
  id: string;
  type: 'trigger' | 'action' | 'condition' | 'transform' | 'output';
  label: string;
  description: string;
  icon: string;
  config: Record<string, unknown>;
  position: { x: number; y: number };
}

export interface SkillConnection {
  id: string;
  from: string;
  to: string;
  fromHandle: string;
  toHandle: string;
}

export interface SkillFlow {
  id: string;
  name: string;
  description: string;
  nodes: SkillNode[];
  connections: SkillConnection[];
  version: number;
  createdAt: number;
  updatedAt: number;
}

const NODE_TYPES: Record<string, Array<{ type: SkillNode['type']; label: string; icon: string; description: string; config: Record<string, unknown> }>> = {
  trigger: [
    { type: 'trigger', label: 'Voice Command', icon: 'MessageSquare', description: 'Trigger on wake word or phrase', config: { phrase: '' } },
    { type: 'trigger', label: 'Scheduled', icon: 'Zap', description: 'Run at specific times', config: { cron: '' } },
    { type: 'trigger', label: 'Webhook', icon: 'Globe', description: 'Receive HTTP requests', config: { path: '' } },
    { type: 'trigger', label: 'App Event', icon: 'Database', description: 'React to app events', config: { event: '' } },
  ],
  action: [
    { type: 'action', label: 'Speak', icon: 'MessageSquare', description: 'Ultron speaks text', config: { text: '' } },
    { type: 'action', label: 'Run Command', icon: 'Code', description: 'Execute shell command', config: { command: '' } },
    { type: 'action', label: 'HTTP Request', icon: 'Globe', description: 'Make API call', config: { url: '', method: 'GET' } },
    { type: 'action', label: 'Control Device', icon: 'Settings', description: 'Control smart home device', config: { deviceId: '', action: '' } },
    { type: 'action', label: 'Send Notification', icon: 'Zap', description: 'Push notification', config: { title: '', body: '' } },
  ],
  condition: [
    { type: 'condition', label: 'If/Else', icon: 'Settings', description: 'Branch based on condition', config: { expression: '' } },
    { type: 'condition', label: 'Time Window', icon: 'Zap', description: 'Only during hours', config: { start: '', end: '' } },
    { type: 'condition', label: 'Check State', icon: 'Database', description: 'Check variable/state', config: { variable: '', operator: '==', value: '' } },
  ],
  transform: [
    { type: 'transform', label: 'Transform Data', icon: 'Code', description: 'Modify data with JS', config: { script: '' } },
    { type: 'transform', label: 'Extract Entity', icon: 'MessageSquare', description: 'Parse entities from text', config: { pattern: '' } },
    { type: 'transform', label: 'Format Text', icon: 'Code', description: 'Template string', config: { template: '' } },
  ],
  output: [
    { type: 'output', label: 'Reply', icon: 'MessageSquare', description: 'Send response to user', config: {} },
    { type: 'output', label: 'Log', icon: 'Code', description: 'Write to log', config: { level: 'info' } },
    { type: 'output', label: 'Store Memory', icon: 'Database', description: 'Save to memory', config: { key: '' } },
  ],
};

const CATEGORY_COLORS = {
  trigger: '#ff6b35',
  action: '#3dffa8',
  condition: '#ffc247',
  transform: '#b388ff',
  output: '#ff4d5e',
};

export function SkillBuilder({ onClose, onSave }: { onClose: () => void; onSave: (flow: SkillFlow) => void }) {
  const [flow, setFlow] = useState<SkillFlow>({
    id: crypto.randomUUID(),
    name: 'Untitled Skill',
    description: '',
    nodes: [],
    connections: [],
    version: 1,
    createdAt: Date.now(),
    updatedAt: Date.now(),
  });
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [connectingFrom, setConnectingFrom] = useState<{ nodeId: string; handle: string } | null>(null);
  const [showNodeMenu, setShowNodeMenu] = useState<{ x: number; y: number; category?: string } | null>(null);
  const [editingFlowName, setEditingFlowName] = useState(false);
  const [viewTransform, setViewTransform] = useState({ x: 0, y: 0, scale: 1 });
  const canvasRef = useRef<HTMLDivElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  // Pan and zoom
  const handleWheel = useCallback((e: React.WheelEvent) => {
    e.preventDefault();
    setViewTransform(prev => {
      const scale = Math.max(0.3, Math.min(2, prev.scale - e.deltaY * 0.001));
      return { ...prev, scale };
    });
  }, []);

  const handleMouseDown = useCallback((e: React.MouseEvent) => {
    if (e.button !== 1 && !(e.button === 0 && e.altKey)) return;
    e.preventDefault();
    const startX = e.clientX;
    const startY = e.clientY;
    const startTransform = viewTransform;

    const move = (me: MouseEvent) => {
      setViewTransform({
        x: startTransform.x + me.clientX - startX,
        y: startTransform.y + me.clientY - startY,
        scale: startTransform.scale,
      });
    };
    const up = () => {
      window.removeEventListener('mousemove', move);
      window.removeEventListener('mouseup', up);
    };
    window.addEventListener('mousemove', move);
    window.addEventListener('mouseup', up);
  }, [viewTransform]);

  // Add node
  const addNode = useCallback((type: string, category: keyof typeof NODE_TYPES, x: number, y: number) => {
    const nodeDef = NODE_TYPES[category].find(n => n.label === type);
    if (!nodeDef) return;

    const newNode: SkillNode = {
      id: crypto.randomUUID(),
      type: nodeDef.type,
      label: nodeDef.label,
      description: nodeDef.description,
      icon: nodeDef.icon,
      config: { ...nodeDef.config },
      position: { x, y },
    };

    setFlow(prev => ({
      ...prev,
      nodes: [...prev.nodes, newNode],
      updatedAt: Date.now(),
    }));
  }, []);

  // Delete node
  const deleteNode = useCallback((nodeId: string) => {
    setFlow(prev => ({
      ...prev,
      nodes: prev.nodes.filter(n => n.id !== nodeId),
      connections: prev.connections.filter(c => c.from !== nodeId && c.to !== nodeId),
      updatedAt: Date.now(),
    }));
  }, []);

  // Update node config
  const updateNodeConfig = useCallback((nodeId: string, config: Record<string, unknown>) => {
    setFlow(prev => ({
      ...prev,
      nodes: prev.nodes.map(n => n.id === nodeId ? { ...n, config: { ...n.config, ...config } } : n),
      updatedAt: Date.now(),
    }));
  }, []);

  // Update node position
  const updateNodePosition = useCallback((nodeId: string, position: { x: number; y: number }) => {
    setFlow(prev => ({
      ...prev,
      nodes: prev.nodes.map(n => n.id === nodeId ? { ...n, position } : n),
      updatedAt: Date.now(),
    }));
  }, []);

  // Handle connection start
  const handleConnectStart = useCallback((nodeId: string, handle: string) => {
    setConnectingFrom({ nodeId, handle });
  }, []);

  // Handle connection end
  const handleConnectEnd = useCallback((nodeId: string, handle: string) => {
    if (!connectingFrom) return;
    if (connectingFrom.nodeId === nodeId) {
      setConnectingFrom(null);
      return;
    }

    // Check if connection already exists
    const exists = flow.connections.some(
      c => c.from === connectingFrom.nodeId && c.to === nodeId && c.fromHandle === connectingFrom.handle && c.toHandle === handle
    );
    if (exists) {
      setConnectingFrom(null);
      return;
    }

    const newConnection: SkillConnection = {
      id: crypto.randomUUID(),
      from: connectingFrom.nodeId,
      to: nodeId,
      fromHandle: connectingFrom.handle,
      toHandle: handle,
    };

    setFlow(prev => ({
      ...prev,
      connections: [...prev.connections, newConnection],
      updatedAt: Date.now(),
    }));
    setConnectingFrom(null);
  }, [connectingFrom, flow.connections]);

  // Delete connection
  const deleteConnection = useCallback((connectionId: string) => {
    setFlow(prev => ({
      ...prev,
      connections: prev.connections.filter(c => c.id !== connectionId),
      updatedAt: Date.now(),
    }));
  }, []);

  // Save flow
  const handleSave = useCallback(() => {
    onSave({ ...flow, updatedAt: Date.now() });
  }, [flow, onSave]);

  // Export flow as JSON
  const handleExport = useCallback(() => {
    const blob = new Blob([JSON.stringify(flow, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${flow.name.replace(/\s+/g, '_')}.skill.json`;
    a.click();
    URL.revokeObjectURL(url);
  }, [flow]);

  // Import flow
  const handleImport = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (event) => {
      try {
        const imported = JSON.parse(event.target?.result as string);
        if (imported.nodes && imported.connections) {
          setFlow({ ...imported, id: crypto.randomUUID(), updatedAt: Date.now() });
        }
      } catch (err) {
        console.error('Failed to import skill:', err);
      }
    };
    reader.readAsText(file);
    e.target.value = '';
  }, []);

  // Get canvas coordinates from screen coordinates
  const screenToCanvas = useCallback((clientX: number, clientY: number) => {
    return {
      x: (clientX - viewTransform.x) / viewTransform.scale,
      y: (clientY - viewTransform.y) / viewTransform.scale,
    };
  }, [viewTransform]);

  // Handle right-click for context menu
  const handleContextMenu = useCallback((e: React.MouseEvent) => {
    e.preventDefault();
    const { x, y } = screenToCanvas(e.clientX, e.clientY);
    setShowNodeMenu({ x, y });
  }, [screenToCanvas]);

  // Handle node menu selection
  const handleAddNodeFromMenu = useCallback((category: keyof typeof NODE_TYPES, type: string) => {
    if (showNodeMenu) {
      addNode(type, category, showNodeMenu.x, showNodeMenu.y);
      setShowNodeMenu(null);
    }
  }, [addNode, showNodeMenu]);

  // Close menus on click outside
  useEffect(() => {
    const handleClick = () => {
      setShowNodeMenu(null);
      setSelectedNodeId(null);
    };
    window.addEventListener('click', handleClick);
    return () => window.removeEventListener('click', handleClick);
  }, []);

  const selectedNode = flow.nodes.find(n => n.id === selectedNodeId);

  return (
    <div className="skill-builder" style={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
      {/* Toolbar */}
      <div className="sb-toolbar" style={{
        display: 'flex', alignItems: 'center', gap: 12, padding: '12px 16px',
        borderBottom: '1px solid var(--color-border)', background: 'var(--color-bg-secondary)'
      }}>
        <button onClick={onClose} className="sb-btn" title="Close" style={{ marginRight: 'auto' }}>
          <X size={18} />
        </button>

        <div className="sb-title" style={{ flex: 1 }}>
          {editingFlowName ? (
            <input
              value={flow.name}
              onChange={(e) => setFlow({ ...flow, name: e.target.value })}
              onBlur={() => setEditingFlowName(false)}
              onKeyDown={(e) => e.key === 'Enter' && setEditingFlowName(false)}
              autoFocus
              style={{ background: 'transparent', border: '1px solid var(--color-border)', padding: '4px 8px', borderRadius: 4, color: 'var(--color-text)', fontSize: 16 }}
            />
          ) : (
            <span onDoubleClick={() => setEditingFlowName(true)} style={{ cursor: 'text', fontWeight: 600, fontSize: 16 }}>
              {flow.name}
            </span>
          )}
        </div>

        <button onClick={handleExport} className="sb-btn" title="Export"><Download size={18} /></button>
        <label className="sb-btn" title="Import"><Upload size={18} /><input type="file" accept=".json" onChange={handleImport} hidden /></label>
        <button onClick={handleSave} className="sb-btn sb-btn-primary" title="Save"><Save size={18} /></button>
      </div>

      {/* Category Palette */}
      <div className="sb-palette" style={{
        display: 'flex', gap: 8, padding: 12, flexWrap: 'wrap',
        borderBottom: '1px solid var(--color-border)', background: 'var(--color-bg)', overflowX: 'auto'
      }}>
        {Object.entries(NODE_TYPES).map(([category, nodes]) => (
          <div key={category} className="sb-category" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{
              fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.1em',
              color: CATEGORY_COLORS[category as keyof typeof CATEGORY_COLORS], fontWeight: 600
            }}>
              {category}
            </span>
            <div style={{ display: 'flex', gap: 4 }}>
              {nodes.map(node => (
                <button
                  key={node.label}
                  onClick={() => {
                    const canvas = canvasRef.current;
                    if (canvas) {
                      const rect = canvas.getBoundingClientRect();
                      const x = (rect.width / 2 - viewTransform.x) / viewTransform.scale;
                      const y = (rect.height / 2 - viewTransform.y) / viewTransform.scale;
                      addNode(node.label, category as keyof typeof NODE_TYPES, x, y);
                    }
                  }}
                  className="sb-palette-node"
                  style={{
                    display: 'flex', alignItems: 'center', gap: 6, padding: '6px 10px',
                    background: 'var(--color-bg-secondary)', border: `1px solid ${CATEGORY_COLORS[category as keyof typeof CATEGORY_COLORS]}`,
                    borderRadius: 6, color: 'var(--color-text)', fontSize: 12, cursor: 'pointer',
                    transition: 'all 0.2s'
                  }}
                  title={node.description}
                >
                  {React.createElement(getIcon(node.icon), { size: 14, style: { color: CATEGORY_COLORS[category as keyof typeof CATEGORY_COLORS] } })}
                  {node.label}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>

      {/* Canvas */}
      <div
        ref={containerRef}
        className="sb-canvas-container"
        style={{ flex: 1, position: 'relative', overflow: 'hidden' }}
        onWheel={handleWheel}
        onMouseDown={handleMouseDown}
        onContextMenu={handleContextMenu}
      >
        <div
          ref={canvasRef}
          className="sb-canvas"
          style={{
            position: 'absolute', top: 0, left: 0, width: '5000px', height: '5000px',
            transform: `translate(${viewTransform.x}px, ${viewTransform.y}px) scale(${viewTransform.scale})`,
            transformOrigin: '0 0',
            backgroundImage: `
              linear-gradient(var(--color-border) 1px, transparent 1px),
              linear-gradient(90deg, var(--color-border) 1px, transparent 1px)
            `,
            backgroundSize: '40px 40px',
          }}
        >
          {/* Connections */}
          <svg style={{ position: 'absolute', top: 0, left: 0, width: '100%', height: '100%', pointerEvents: 'none' }}>
            {flow.connections.map(conn => {
              const fromNode = flow.nodes.find(n => n.id === conn.from);
              const toNode = flow.nodes.find(n => n.id === conn.to);
              if (!fromNode || !toNode) return null;

              const fromX = fromNode.position.x + 160;
              const fromY = fromNode.position.y + 30 + (conn.fromHandle === 'output' ? 60 : 0);
              const toX = toNode.position.x;
              const toY = toNode.position.y + 30 + (conn.toHandle === 'input' ? 60 : 0);

              const midX = (fromX + toX) / 2;
              return (
                <path
                  key={conn.id}
                  d={`M ${fromX} ${fromY} C ${midX} ${fromY} ${midX} ${toY} ${toX} ${toY}`}
                  stroke="var(--color-border)"
                  strokeWidth={2}
                  fill="none"
                  style={{ transition: 'stroke 0.2s' }}
                  markerEnd="url(#arrowhead)"
                />
              );
            })}
            {connectingFrom && (
              <path
                d={`M ${0} ${0} L ${0} ${0}`}
                stroke="var(--color-accent)"
                strokeWidth={2}
                fill="none"
                strokeDasharray="5,5"
                style={{ opacity: 0.6 }}
              />
            )}
            <defs>
              <marker id="arrowhead" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
                <polygon points="0 0, 10 3.5, 0 7" fill="var(--color-border)" />
              </marker>
            </defs>
          </svg>

          {/* Nodes */}
          {flow.nodes.map(node => (
            <SkillBuilderNode
              key={node.id}
              node={node}
              selected={selectedNodeId === node.id}
              color={CATEGORY_COLORS[node.type as keyof typeof CATEGORY_COLORS]}
              onSelect={() => setSelectedNodeId(node.id)}
              onDrag={(pos) => updateNodePosition(node.id, pos)}
              onConnectStart={handleConnectStart}
              onConnectEnd={handleConnectEnd}
              onDelete={() => deleteNode(node.id)}
              onConfigChange={(config) => updateNodeConfig(node.id, config)}
            />
          ))}

          {/* Connection preview line */}
          {connectingFrom && (
            <div style={{ position: 'absolute', pointerEvents: 'none' }} />
          )}
        </div>

        {/* Mini-map */}
        <div className="sb-minimap" style={{
          position: 'absolute', bottom: 20, right: 20, width: 150, height: 150,
          border: '1px solid var(--color-border)', borderRadius: 8, overflow: 'hidden',
          background: 'var(--color-bg-secondary)', pointerEvents: 'none'
        }}>
          <div style={{
            width: '100%', height: '100%',
            transform: `scale(${150 / 5000 * viewTransform.scale}) translate(${viewTransform.x / viewTransform.scale}px, ${viewTransform.y / viewTransform.scale}px)`,
            transformOrigin: '0 0',
          }}>
            {flow.nodes.map(node => (
              <div
                key={node.id}
                style={{
                  position: 'absolute',
                  left: node.position.x * (150 / 5000),
                  top: node.position.y * (150 / 5000),
                  width: 160 * (150 / 5000),
                  height: 100 * (150 / 5000),
                  background: CATEGORY_COLORS[node.type as keyof typeof CATEGORY_COLORS],
                  opacity: 0.6,
                  borderRadius: 2,
                }}
              />
            ))}
          </div>
          <div style={{
            position: 'absolute', border: '2px solid var(--color-accent)',
            left: (-viewTransform.x / viewTransform.scale) * (150 / 5000),
            top: (-viewTransform.y / viewTransform.scale) * (150 / 5000),
            width: (containerRef.current?.clientWidth || 800) / viewTransform.scale * (150 / 5000),
            height: (containerRef.current?.clientHeight || 600) / viewTransform.scale * (150 / 5000),
            pointerEvents: 'none'
          }} />
        </div>

        {/* Zoom controls */}
        <div className="sb-zoom" style={{
          position: 'absolute', bottom: 180, right: 20, display: 'flex', flexDirection: 'column', gap: 4
        }}>
          <button onClick={() => setViewTransform(p => ({ ...p, scale: Math.min(2, p.scale + 0.1) }))} className="sb-zoom-btn">+</button>
          <button onClick={() => setViewTransform(p => ({ ...p, scale: Math.max(0.3, p.scale - 0.1) }))} className="sb-zoom-btn">-</button>
          <button onClick={() => setViewTransform({ x: 0, y: 0, scale: 1 })} className="sb-zoom-btn">⌂</button>
          <span style={{ textAlign: 'center', fontSize: 11, color: 'var(--color-text-tertiary)' }}>
            {Math.round(viewTransform.scale * 100)}%
          </span>
        </div>
      </div>

      {/* Node Config Panel */}
      {selectedNode && (
        <div className="sb-config" style={{
          width: 320, borderLeft: '1px solid var(--color-border)', background: 'var(--color-bg-secondary)',
          padding: 16, overflowY: 'auto'
        }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
            <h3 style={{ margin: 0, fontSize: 14, fontWeight: 600 }}>{selectedNode.label}</h3>
            <button onClick={() => setSelectedNodeId(null)} className="sb-btn"><X size={16} /></button>
          </div>
          <p style={{ fontSize: 12, color: 'var(--color-text-tertiary)', marginBottom: 16 }}>{selectedNode.description}</p>

          {Object.entries(selectedNode.config).map(([key, value]) => (
            <div key={key} style={{ marginBottom: 12 }}>
              <label style={{ display: 'block', fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.05em', color: 'var(--color-text-tertiary)', marginBottom: 4 }}>
                {key}
              </label>
              <input
                type="text"
                value={value as string}
                onChange={(e) => updateNodeConfig(selectedNode.id, { [key]: e.target.value })}
                style={{ width: '100%', padding: '8px 10px', background: 'var(--color-bg)', border: '1px solid var(--color-border)', borderRadius: 6, color: 'var(--color-text)', fontSize: 13 }}
              />
            </div>
          ))}

          {Object.keys(selectedNode.config).length === 0 && (
            <p style={{ color: 'var(--color-text-tertiary)', fontSize: 13, fontStyle: 'italic' }}>
              No configuration options for this node.
            </p>
          )}
        </div>
      )}

      {/* Add Node Context Menu */}
      {showNodeMenu && (
        <div
          className="sb-node-menu"
          style={{
            position: 'fixed',
            left: showNodeMenu.x + viewTransform.x,
            top: showNodeMenu.y + viewTransform.y,
            zIndex: 100,
            background: 'var(--color-bg-secondary)',
            border: '1px solid var(--color-border)',
            borderRadius: 8,
            padding: 8,
            boxShadow: '0 8px 32px rgba(0,0,0,0.4)',
          }}
        >
          {Object.entries(NODE_TYPES).map(([category, nodes]) => (
            <div key={category} style={{ marginBottom: 8 }}>
              <div style={{ fontSize: 10, textTransform: 'uppercase', color: CATEGORY_COLORS[category as keyof typeof CATEGORY_COLORS], marginBottom: 4, paddingLeft: 8 }}>
                {category}
              </div>
              {nodes.map(node => (
                <button
                  key={node.label}
                  onClick={(e) => { e.stopPropagation(); handleAddNodeFromMenu(category as keyof typeof NODE_TYPES, node.label); }}
                  style={{
                    display: 'flex', alignItems: 'center', gap: 8, width: '100%', padding: '8px 12px',
                    background: 'transparent', border: 'none', color: 'var(--color-text)',
                    fontSize: 13, cursor: 'pointer', borderRadius: 4, textAlign: 'left'
                  }}
                >
                  {React.createElement(getIcon(node.icon), { size: 14, style: { color: CATEGORY_COLORS[category as keyof typeof CATEGORY_COLORS] } })}
                  {node.label}
                </button>
              ))}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

interface SkillBuilderNodeProps {
  node: SkillNode;
  selected: boolean;
  color: string;
  onSelect: () => void;
  onDrag: (pos: { x: number; y: number }) => void;
  onConnectStart: (nodeId: string, handle: string) => void;
  onConnectEnd: (nodeId: string, handle: string) => void;
  onDelete: () => void;
  onConfigChange: (config: Record<string, unknown>) => void;
}

function SkillBuilderNode({ node, selected, color, onSelect, onDrag, onConnectStart, onConnectEnd, onDelete, onConfigChange }: SkillBuilderNodeProps) {
  const [isDragging, setIsDragging] = useState(false);
  const dragStart = useRef({ x: 0, y: 0, nodeX: 0, nodeY: 0 });

  const handleMouseDown = (e: React.MouseEvent) => {
    if (e.target !== e.currentTarget) return;
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(true);
    onSelect();
    dragStart.current = { x: e.clientX, y: e.clientY, nodeX: node.position.x, nodeY: node.position.y };

    const move = (me: MouseEvent) => {
      onDrag({
        x: dragStart.current.nodeX + (me.clientX - dragStart.current.x),
        y: dragStart.current.nodeY + (me.clientY - dragStart.current.y),
      });
    };
    const up = () => {
      setIsDragging(false);
      window.removeEventListener('mousemove', move);
      window.removeEventListener('mouseup', up);
    };
    window.addEventListener('mousemove', move);
    window.addEventListener('mouseup', up);
  };

  return (
    <div
      className="sb-node"
      style={{
        position: 'absolute',
        left: node.position.x,
        top: node.position.y,
        width: 180,
        background: 'var(--color-bg-secondary)',
        border: `2px solid ${selected ? color : 'var(--color-border)'}`,
        borderRadius: 10,
        boxShadow: selected ? `0 0 20px ${color}40` : '0 4px 16px rgba(0,0,0,0.3)',
        transition: 'all 0.2s',
        zIndex: selected ? 10 : 1,
      }}
      onMouseDown={handleMouseDown}
      onClick={(e) => { e.stopPropagation(); onSelect(); }}
    >
      {/* Header */}
      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        padding: '8px 10px', background: color, color: '#000',
        borderRadius: '8px 8px 0 0', fontSize: 12, fontWeight: 600
      }}>
        <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          {React.createElement(getIcon(node.icon), { size: 14 })}
          {node.label}
        </span>
        <button onClick={(e) => { e.stopPropagation(); onDelete(); }} style={{
          background: 'rgba(0,0,0,0.2)', border: 'none', borderRadius: 4, width: 20, height: 20,
          display: 'flex', alignItems: 'center', justifyContent: 'center', cursor: 'pointer', color: '#000'
        }}>
          <X size={12} />
        </button>
      </div>

      {/* Connection handles */}
      <div style={{ position: 'absolute', left: -6, top: '50%', transform: 'translateY(-50%)', zIndex: 5 }}>
        <div
          className="sb-handle"
          style={{ width: 12, height: 12, borderRadius: '50%', background: color, border: '2px solid var(--color-bg)', cursor: 'crosshair' }}
          onMouseDown={(e) => { e.stopPropagation(); onConnectStart(node.id, 'output'); }}
          onMouseUp={(e) => { e.stopPropagation(); onConnectEnd(node.id, 'input'); }}
          title="Connect output"
        />
      </div>
      <div style={{ position: 'absolute', right: -6, top: '50%', transform: 'translateY(-50%)', zIndex: 5 }}>
        <div
          className="sb-handle"
          style={{ width: 12, height: 12, borderRadius: '50%', background: color, border: '2px solid var(--color-bg)', cursor: 'crosshair' }}
          onMouseDown={(e) => { e.stopPropagation(); onConnectStart(node.id, 'input'); }}
          onMouseUp={(e) => { e.stopPropagation(); onConnectEnd(node.id, 'output'); }}
          title="Connect input"
        />
      </div>

      {/* Config preview */}
      <div style={{ padding: 10 }}>
        {Object.entries(node.config).slice(0, 3).map(([key, value]) => (
          <div key={key} style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, marginBottom: 4 }}>
            <span style={{ color: 'var(--color-text-tertiary)', textTransform: 'capitalize' }}>{key}</span>
            <span style={{ color: 'var(--color-text)', fontFamily: 'monospace', maxWidth: 100, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {String(value).slice(0, 20)}
            </span>
          </div>
        ))}
        {Object.keys(node.config).length > 3 && (
          <div style={{ fontSize: 11, color: 'var(--color-text-tertiary)' }}>
            +{Object.keys(node.config).length - 3} more...
          </div>
        )}
        {Object.keys(node.config).length === 0 && (
          <div style={{ fontSize: 11, color: 'var(--color-text-tertiary)', fontStyle: 'italic' }}>
            No config
          </div>
        )}
      </div>
    </div>
  );
}