import argparse, json
from desk.agent_loop import run_agent
from desk.agent_budget import AgentBudget

def main():
    p=argparse.ArgumentParser()
    p.add_argument('question')
    p.add_argument('--max-steps',type=int,default=15)
    p.add_argument('--max-tokens',type=int,default=120000)
    p.add_argument('--max-seconds',type=float,default=180)
    p.add_argument('--max-cost-usd',type=float)
    a=p.parse_args()
    r=run_agent(a.question,AgentBudget(max_steps=a.max_steps,max_tokens=a.max_tokens,max_seconds=a.max_seconds,max_cost_usd=a.max_cost_usd))
    print(r['answer'])
    print(json.dumps({k:v for k,v in r.items() if k not in ('answer','completed')},indent=2))
    print('Audited successful tools:',len(r['completed']))

if __name__=='__main__': main()
