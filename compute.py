
def compute_gains(stake, days, withdraw_schedule=7):
    current_day = 0
    total_withdraw = 0
    while days > current_day:
        usable_stake = stake*0.7
        interest = int(usable_stake*0.3)
        
        stake += interest
        
        print(f"Day {current_day+1} | Interest = {interest} | Balance = {stake}")
        
        current_day += 1
        
        if current_day % withdraw_schedule == 0:
            withdraw = int(stake*0.5)
            print("-----------------------------------------------")
            print(f"Week {int(current_day / withdraw_schedule)} | Withdraw = {withdraw}")
            print("-----------------------------------------------")
            stake -= withdraw
            total_withdraw += withdraw
            
    return total_withdraw            
    

if __name__ == "__main__":
    amount = 50
    days = 30
    
    print("Tabulation of estimated gains accrued (R.O.I)")
    print("Weekly withdrawal of 50% of the total balance")
    print("-----------------------------------------------")
    print(f"Amount Invested = {amount}")
    print(f"Days = {days}")
    print("-----------------------------------------------")
    
    total_withdraw = compute_gains(
        stake=amount,
        days=days,
        withdraw_schedule=7
    )
    print("-----------------------------------------------")
    print(f"Total Withdrawn = {total_withdraw}")
    print("-----------------------------------------------")
    
    
