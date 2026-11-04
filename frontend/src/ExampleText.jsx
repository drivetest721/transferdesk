import React from 'react';

function renderText(text){const parts=text.split(/(\bExamples?:[\s\S]*?(?:[.!?](?=\s|$)|$))/gi);return parts.map((part,index)=>/^Examples?:/i.test(part)?<strong className="example-text" key={index}>{part}</strong>:part);}
function emphasize(children){const list=React.Children.toArray(children);if(list.every(item=>typeof item==='string'||typeof item==='number'))return renderText(list.join(''));return list.map((child,index)=>typeof child==='string'?<React.Fragment key={index}>{renderText(child)}</React.Fragment>:React.isValidElement(child)&&child.props.children!=null?React.cloneElement(child,{},emphasize(child.props.children)):child);}
export default function ExampleText({children}){return <>{emphasize(children)}</>;}
