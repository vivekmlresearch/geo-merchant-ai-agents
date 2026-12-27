import {LitElement, html, css} from 'lit';
class LabLink extends LitElement {
  static override styles = css`a{color:#a6ecd3;font-weight:600}`;
  override render(){return html`<a href="/twin.html">Decision lab</a>`;}
}
if (!customElements.get('mv-lab-link')) customElements.define('mv-lab-link',LabLink);
