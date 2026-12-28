"use strict";
(() => {
  const data = JSON.parse($("#knowledge-data").textContent);
  const style = getComputedStyle(document.documentElement);
  const color = key => style.getPropertyValue("--" + key).trim();
  const nodes = data.nodes.map(n => ({
    id: n.id, label: n.kind + "\n" + (n.label.length > 24 ? n.label.slice(0,22)+"…" : n.label),
    shape:"box", margin:10, font:{face:"IBM Plex Sans",size:14,color:color("ink")},
    borderWidth: n === data.nodes[0] ? 3 : 1,
    color: {background:color("card"),border:color(n.kind === "Indicator" ? "warn" : n.kind === "Buyer" ? "teal" : "brand"),
            highlight:{background:color("bg"),border:color("brand")}}
  }));
  // Lay out the focal award between its evidence and parties. Reserve free layout for paths.
  const path = new URLSearchParams(location.search).get("target");
  const canvasBox = $("#network");
  if (!path) {
    const focal = nodes[0].id;
    const parties = data.edges.filter(e=>e.to===focal).map(e=>e.from);
    const columns = [[],[nodes[0]],[],[],[]];
    for (const node of nodes.slice(1)) {
      const type = node.id.split(":")[0];
      if (parties.includes(node.id)) columns[2].push(node);
      else if (type==="Contract") columns[3].push(node);
      else if (type==="Buyer" || type==="Supplier") columns[4].push(node);
      else if (type==="Community") columns[2].push(node);
      else columns[0].push(node);
    }
    const height = Math.max(460, ...columns.map(c=>c.length*84));
    canvasBox.style.height=height+"px";
    columns.forEach((col,i)=>col.forEach((n,j)=>{
      n.x=i*212;
      n.y=(j-(col.length-1)/2)*Math.min(175,height/col.length);
    }));
  }
  const points = new vis.DataSet(nodes);
  const net = new vis.Network($("#network"), {nodes:points, edges:data.edges}, {
    layout:{randomSeed:32}, physics:!path ? false : {solver:"repulsion",repulsion:{nodeDistance:205,springLength:180},stabilization:{iterations:250}},
    edges:{arrows:"to",smooth:false,color:color("muted"),font:{size:11,align:"middle"}},
    interaction:{hover:true}
  });
  function fitGraph(){
    const ids=points.get().filter(n=>!n.hidden).map(n=>n.id);
    net.fit({nodes:ids});
  }
  if (path) net.once("stabilizationIterationsDone",()=>{net.setOptions({physics:false});fitGraph();});
  else fitGraph();
  const selected = e => data.nodes.find(n=>n.id === e.nodes[0]);
  const kinds=new Set(data.nodes.map(n=>n.kind));
  let active=data.nodes[0], isolated=false;
  const picker=$("#inspect");
  for(const n of data.nodes) picker.add(new Option(n.kind+" · "+n.label,n.id));
  function inspect(n){
    active=n;
    picker.value=n.id;
    const box=$("#selected");
    box.replaceChildren();
    const title=document.createElement("h3");
    title.textContent=n.label;
    box.append(title);
    if(n.url){
      const a=document.createElement("a");
      a.href=n.url; a.textContent="Open "+n.kind.toLowerCase(); box.append(a);
    }
    const list=document.createElement("ul");
    for(const edge of data.edges.filter(e=>e.from===n.id||e.to===n.id)){
      const from=data.nodes.find(p=>p.id===edge.from),to=data.nodes.find(p=>p.id===edge.to);
      const li=document.createElement("li");
      li.textContent=from.label+" "+edge.label+" "+to.label;
      list.append(li);
    }
    box.append(list);
    net.selectNodes([n.id]);
  }
  const filters=[];
  function update(){
    const visible=filters.filter(el=>el.checked).map(el=>el.value);
    const related=new Set(net.getConnectedNodes(active.id));
    points.update(data.nodes.map(n=>({id:n.id,hidden:n!==active &&
      (!visible.includes(n.kind)||(isolated&&!related.has(n.id)))})));
    $("#branch").textContent=isolated?"Expand graph":"Isolate connections";
    inspect(active);
    fitGraph();
  }
  for(const kind of kinds){
    const label=document.createElement("label"),el=document.createElement("input");
    label.className="check";el.type="checkbox";el.checked=true;el.value=kind;
    el.onchange=update;filters.push(el);
    label.append(el,kind+" ("+data.nodes.filter(n=>n.kind===kind).length+")");
    $("#types").append(label);
  }
  picker.onchange=()=>{active=data.nodes.find(n=>n.id===picker.value);update();};
  $("#branch").onclick=()=>{isolated=!isolated;update();};
  net.on("selectNode",e=>{if(selected(e)) inspect(selected(e));});
  inspect(active);
  const shell=$("#graph-shell");
  $("#full").onclick=()=>{
    shell.classList.add("expanded");
    layout();
  };
  const exit=document.createElement("button");
  exit.textContent="Exit full screen";exit.className="btn secondary exit";
  shell.querySelector("aside").prepend(exit);
  exit.onclick=()=>{shell.classList.remove("expanded");layout();};
  document.addEventListener("keydown",e=>{if(e.key==="Escape"&&shell.classList.contains("expanded"))exit.click();});
  function layout(){requestAnimationFrame(()=>{net.redraw();fitGraph();});}
  new ResizeObserver(layout).observe(canvasBox);
  net.on("doubleClick",e=>{const n=selected(e); if(n?.url) location.href=n.url;});
  $("#fit").onclick=fitGraph;
  $("#save").onclick=()=>{
    net.once("afterDrawing",ctx=>{
      const canvas=document.createElement("canvas");
      canvas.width=ctx.canvas.width;canvas.height=ctx.canvas.height;
      const target=canvas.getContext("2d");
      target.fillStyle=color("card");target.fillRect(0,0,canvas.width,canvas.height);
      target.drawImage(ctx.canvas,0,0);
      const link=document.createElement("a");
      link.download="award-"+nodes[0].id.split(":")[1]+".png";
      link.href=canvas.toDataURL();link.click();
    });
    net.redraw();
  };
})();
