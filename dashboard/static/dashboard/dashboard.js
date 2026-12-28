"use strict";
const years = JSON.parse($("#trend-data").textContent);
const bands = JSON.parse($("#bands").textContent);
const series = $("#series");
function showYears() {
  drawChart("activity", {
    type:"bar",
    data:{labels:years.map(t=>t.tender_year), datasets:[{
      data:years.map(t=>t[series.value]),label:series.selectedOptions[0].text,
      backgroundColor:"#176b87",hoverBackgroundColor:"#147d74",maxBarThickness:36,borderRadius:2
    }]},
    options:{maintainAspectRatio:false, plugins:{legend:{display:false}},
      scales:{x:{grid:{display:false}, ticks:{maxRotation:0}},y:{beginAtZero:true,ticks:{precision:0,maxTicksLimit:6}}},
      onClick:(_,items)=>{if(items.length){$("#scope select[name=year]").value=years[items[0].index].tender_year;$("#scope").requestSubmit();}}
    }
  });
}
series.onchange=showYears;
showYears();
drawChart("risk",{type:"doughnut",data:{labels:bands.map(b=>b[0]),datasets:[{
  data:bands.map(b=>b[1]),backgroundColor:["#A12B3A","#C25B26","#CF953D","#237A57"],borderWidth:2}]},
  options:{maintainAspectRatio:false,cutout:"74%",plugins:{legend:{display:false}},
    onClick:(_,items)=>{if(items.length) document.querySelectorAll(".risk-list a")[items[0].index]?.click();}}});
document.querySelectorAll("[data-count]").forEach(el=>el.textContent=Number(el.dataset.count).toLocaleString("en"));
