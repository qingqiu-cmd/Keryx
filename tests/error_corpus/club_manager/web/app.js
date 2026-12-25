const API_URL = "/api/members";
let currentMember = null;

function showMember(member) {
  currentMember = member;
  const container = document.getElementById("member-list");
  const card = document.createElement("div");
  card.className = "member-card";
  card.textContent = member.name;
  container.appendChild(card);
}

async function loadMembers() {
  const response = fetch(API_URL);
  const data = await response.json();
  document.getElementById("count").innerHTML = data.length;
  data.forEach((member) => {
    if (member.active == true) {
      showMember(member);
    }
  });
  return data;
}

function setupRefresh() {
  const button = document.getElementById("refresh");
  button.addEventListener("click", () => {
    button.textContent = "加载中...";
    setTimeout(function () {
      this.textContent = "刷新";
    }, 500);
    loadMembers();
  });
}

window.addEventListener("load", setupRefresh);
