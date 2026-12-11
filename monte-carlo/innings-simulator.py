import numpy as np

def simulate_innings(
    rng, 
    options = [0, 1, 2, 3, 4, 6, -1],
    probs = [0.2, 0.3, 0.2, 0.05, 0.1, 0.07, 0.08], 
    verbose=False,
    target = None
):
    balls_left = 120
    score = 0
    wickets_lost = 0
    overs = 0

    all_scores = rng.choice(options, size=120, p=probs)

    while balls_left > 0 and wickets_lost < 10:
        ball_event = all_scores[120 - balls_left]
        if ball_event == -1:
            wickets_lost += 1
        else:
            score += int(ball_event)
        balls_left -= 1

        if balls_left % 6 == 0:
            overs += 1
            if verbose:
                print(f'End of over: {overs}, Score: {score}/{wickets_lost}')
        
        if wickets_lost == 10 and verbose:
            print(f'End of innings: {overs}.{(120 - balls_left)% 6}, Score: {score}/10')

        if target is not None and score >= target:
            break
    
    return score, wickets_lost, balls_left

def decide_winner(team_a_score, team_b_score):
    if team_a_score > team_b_score:
        return 1
    elif team_a_score < team_b_score:
        return 2
    else: 
        return 0

if __name__ == '__main__':
    rng = np.random.default_rng()
    series_winner = []
    no_of_matches = 100000

    for i in range(no_of_matches):
        team_a_score, team_a_wickets, team_a_balls_left = simulate_innings(rng, probs=[0.22, 0.31, 0.2, 0.05, 0.1, 0.07, 0.05])
        team_b_score, team_b_wickets, team_b_balls_left = simulate_innings(rng, target = team_a_score + 1)
        series_winner.append(decide_winner(team_a_score, team_b_score))

    a_p = series_winner.count(1) / no_of_matches
    b_p = series_winner.count(2) / no_of_matches
    a_se =  (a_p * (1 - a_p) / no_of_matches) ** 0.5
    b_se =  (b_p * (1 - b_p) / no_of_matches) ** 0.5
    print('A win probability:', f'{a_p:.4f} ± {a_se:.4f}')
    print('B win probability:', f'{b_p:.4f} ± {b_se:.4f}')
    print('Tie: ', series_winner.count(0) / no_of_matches)