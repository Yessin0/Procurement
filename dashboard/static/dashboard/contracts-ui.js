"use strict";
const headings = document.querySelectorAll("#records thead th");
headings.forEach((th,index)=>{
  if (!index) return;
  const box = document.createElement("input"), label=document.createElement("label");
  box.type="checkbox"; box.checked=true; label.className="check";
  label.append(box,th.textContent);
  $("#column-list").append(label);
  box.onchange=()=>{
    document.querySelectorAll("#records tr").forEach(r=>{
      if(r.cells[index]) r.cells[index].hidden=!box.checked;
    });
  };
});
if($("#yearly")){
  const history=JSON.parse($("#timeline").textContent);
  drawChart("yearly",{type:"line",data:{labels:history.map(r=>r.tender_year),datasets:[
    {label:"Mean risk",data:history.map(r=>r.mean),borderColor:"#147d74",backgroundColor:"#147d74",yAxisID:"risk"},
    {type:"bar",label:"Contracts",data:history.map(r=>r.total),backgroundColor:"#c1d9e3",yAxisID:"counts",maxBarThickness:40}
  ]},options:{maintainAspectRatio:false,scales:{counts:{beginAtZero:true,ticks:{precision:0}},risk:{min:0,max:1,position:"right",grid:{display:false}}}}});
}
document.querySelectorAll("[data-tab]").forEach(tab=>{
  tab.onclick=()=>{
    document.querySelectorAll("[data-tab]").forEach(t=>t.setAttribute("aria-pressed",String(t===tab)));
    if(tab.dataset.tab==="cases") $("[data-panel=cases] details").open=true;
    document.querySelectorAll("[data-panel]").forEach(panel=>panel.hidden=tab.dataset.tab!=="all" && panel.dataset.panel!==tab.dataset.tab);
  };
});